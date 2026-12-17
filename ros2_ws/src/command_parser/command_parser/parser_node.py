"""parser_node: /voice/text -> normalize -> acil -> hizli yol -> llm -> /drone/command"""
import queue
import threading

from drone_interfaces.msg import CommandList, DroneCommand, Feedback, VoiceText
import rclpy
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup, ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from std_msgs.msg import String

from .fast_path import acil_mi
from .komut_cozucu import KomutCozucu
from .llm_client import LLMIstemcisi
from .normalize import normalize
from .prompt import KISA_SISTEM_PROMPT, SISTEM_PROMPT
from .schema import msg_alanlarina


def adim_to_msg(adim):
    msg = DroneCommand()
    for alan, deger in msg_alanlarina(adim).items():
        setattr(msg, alan, deger)
    return msg


class ParserNode(Node):

    def __init__(self):
        super().__init__('command_parser')
        p = self.declare_parameter
        llm_acik = p('llm_acik', True).value
        url = p('llm_url', 'http://127.0.0.1:8080').value
        kisa_prompt = p('kisa_prompt', False).value  # faz 4: fine-tune'lu model
        llm = None
        if llm_acik:
            llm = LLMIstemcisi(
                url=url,
                model=p('llm_model', 'yerel').value,
                zaman_asimi=float(p('llm_zaman_asimi_s', 5.0).value),
                max_tokens=int(p('llm_max_tokens', 128).value),
                sistem_prompt=KISA_SISTEM_PROMPT if kisa_prompt else SISTEM_PROMPT,
            )
        self.llm = llm
        self.cozucu = KomutCozucu(
            llm=llm,
            hizli_yol=p('hizli_yol_acik', True).value,
            onbellek_boyutu=int(p('onbellek_boyutu', 256).value),
        )

        self.komut_pub = self.create_publisher(CommandList, '/drone/command', 10)
        self.feedback_pub = self.create_publisher(Feedback, '/drone/feedback', 10)

        # acil yol llm'i beklemesin, llm cagrilari kilitle sirayla
        self._kilit = threading.Lock()
        # llm'e giden cumleler tek isci thread'inde sirayla cozulur: callback thread'leri kilitte
        # beklemez, boylece "DUR!" icin her zaman bos executor thread'i kalir
        self._is_kuyrugu: queue.Queue = queue.Queue(maxsize=8)
        # her acil komutta artar: ondan once kuyruga girmis / llm'de olan cumlelerin sonucu yayinlanmaz
        self._iptal_nesli = 0
        self._nesil_kilit = threading.Lock()
        self._isci = threading.Thread(target=self._isci_dongusu, name='parser_isci', daemon=True)
        self._isci.start()
        grup = ReentrantCallbackGroup()
        self.create_subscription(String, '/voice/text', self._metin_cb, 10, callback_group=grup)
        self.create_subscription(VoiceText, '/voice/stt', self._ses_cb, 10, callback_group=grup)

        if llm is not None:
            self._isinma_timer = self.create_timer(
                0.1, self._isit, callback_group=MutuallyExclusiveCallbackGroup())
        self.get_logger().info(f'Parser hazır (LLM: {url if llm else "kapalı"})')

    def _isit(self):
        self._isinma_timer.cancel()
        with self._kilit:
            if not self.llm.saglikli():
                self.get_logger().warning(
                    f'llama-server\'a ulaşılamadı ({self.llm.url}); yalnızca hızlı yol çalışır')
                return
            sonuc = self.llm.isit()
        if sonuc.basarili:
            self.get_logger().info(f'LLM ısınma isteği: {sonuc.sure_ms:.0f} ms')
        else:
            self.get_logger().warning(f'LLM ısınma başarısız: {sonuc.hata}')

    def _metin_cb(self, msg):
        self._isle(msg.data)

    def _ses_cb(self, msg):
        if not msg.metin.strip():
            return
        self._isle(msg.metin, msg)

    def _isle(self, ham, ses=None):
        t_metin = self.get_clock().now()
        # acil kelimeler kilidi (llm'i) beklemez; bekleyen ve llm'deki tum cumleleri gecersiz kilar
        if acil_mi(normalize(ham)) or acil_mi(ham):
            with self._nesil_kilit:
                self._iptal_nesli += 1
            atilan = 0
            while True:
                try:
                    self._is_kuyrugu.get_nowait()
                    self._is_kuyrugu.task_done()
                    atilan += 1
                except queue.Empty:
                    break
            if atilan:
                self.get_logger().warning(f'acil komut: bekleyen {atilan} cümle iptal edildi')
            cozum = self.cozucu.coz(ham)
            self._yayinla(ham, ses, t_metin, cozum, None)
            return
        with self._nesil_kilit:
            nesil = self._iptal_nesli
        try:
            self._is_kuyrugu.put_nowait((ham, ses, t_metin, nesil))
        except queue.Full:
            self.get_logger().warning(f'parser meşgul, cümle atlandı: "{ham}"')
            self.feedback_pub.publish(Feedback(durum='reddedildi', mesaj=f'meşgulüm, tekrar söyleyin: "{ham}"'))

    def _isci_dongusu(self):
        while True:
            ham, ses, t_metin, nesil = self._is_kuyrugu.get()
            try:
                with self._kilit:
                    cozum = self.cozucu.coz(ham)
                self._yayinla(ham, ses, t_metin, cozum, nesil)
            except Exception as e:  # noqa: BLE001 - tek hata isciyi oldurmesin
                self.get_logger().error(f'"{ham}" işlenemedi: {e!r}')
            finally:
                self._is_kuyrugu.task_done()

    def _yayinla(self, ham, ses, t_metin, cozum, nesil):
        """nesil None = acil yol (her zaman yayinlanir)"""
        t_hazir = self.get_clock().now()

        if not cozum.komut_var:
            self.get_logger().info(
                f'"{ham}" -> komut yok [{cozum.kaynak}] {cozum.hata} ({cozum.sure_ms:.1f} ms)')
            self.feedback_pub.publish(Feedback(
                durum='reddedildi', mesaj=f'anlamadım: "{cozum.metin}" ({cozum.hata})'))
            return

        cikti = CommandList()
        if ses is not None:
            cikti.t_konusma_bitti = ses.t_konusma_bitti
            cikti.t_stt_bitti = ses.t_stt_bitti
            cikti.ses_kaynagi = ses.kaynak
        cikti.t_metin_geldi = t_metin.to_msg()
        cikti.t_komut_hazir = t_hazir.to_msg()
        cikti.adimlar = [adim_to_msg(a) for a in cozum.adimlar]
        cikti.kuyruga_ekle = cozum.kuyruga_ekle
        cikti.metin = cozum.metin
        cikti.kaynak = cozum.kaynak
        with self._nesil_kilit:  # kontrol ile yayin arasina acil komut giremesin
            if nesil is not None and nesil != self._iptal_nesli:
                self.get_logger().warning(f'"{ham}" acil komuttan önce söylenmişti; yayınlanmadı')
                return
            self.komut_pub.publish(cikti)

        llm = f', LLM {cozum.llm_ms:.0f} ms' if cozum.kaynak == 'llm' else ''
        self.get_logger().info(
            f'"{ham}" -> "{cozum.metin}" -> {cozum.adimlar} '
            f'[{cozum.kaynak}{", kuyruğa" if cozum.kuyruga_ekle else ""}] '
            f'{cozum.sure_ms:.1f} ms{llm}')


def main(args=None):
    rclpy.init(args=args)
    node = ParserNode()
    yurutucu = MultiThreadedExecutor(num_threads=3)
    yurutucu.add_node(node)
    try:
        yurutucu.spin()
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
