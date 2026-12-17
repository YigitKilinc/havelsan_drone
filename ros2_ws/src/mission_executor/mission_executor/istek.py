"""istek kimliği takibi (ros'tan bağımsız): hangi adım hangi telefon isteğinden geldi, hangi istek iptal edildi"""
from collections import OrderedDict, deque
from typing import Any, Iterable, Iterator, Tuple


class KomutKuyrugu:
    """adımları geldikleri isteğin kimliğiyle birlikte tutan kuyruk (deque gibi davranır: len, bool, iter)"""

    def __init__(self):
        self._k: deque = deque()  # (adım, istek_id)

    def __len__(self) -> int:
        return len(self._k)

    def __bool__(self) -> bool:
        return bool(self._k)

    def __iter__(self) -> Iterator[Any]:
        return (adim for adim, _ in self._k)

    def clear(self):
        self._k.clear()

    def ekle(self, adimlar: Iterable[Any], istek_id: str = ''):
        self._k.extend((a, istek_id) for a in adimlar)

    def popleft(self) -> Tuple[Any, str]:
        return self._k.popleft()

    def istegi_cikar(self, istek_id: str) -> int:
        """o isteğin bekleyen adımlarını çıkarır (diğer isteklerinkiler sırasıyla kalır); çıkan sayısı"""
        if not istek_id:
            return 0
        once = len(self._k)
        self._k = deque((a, i) for a, i in self._k if i != istek_id)
        return once - len(self._k)


class IptalDefteri:
    """iptal edilen istek kimlikleri (sınırlı). İptal, isteğin komutundan önce de gelebilir."""

    def __init__(self, boyut: int = 512):
        self._k: OrderedDict = OrderedDict()
        self.boyut = boyut

    def ekle(self, istek_id: str):
        if not istek_id:
            return
        self._k[istek_id] = None
        self._k.move_to_end(istek_id)
        while len(self._k) > self.boyut:
            self._k.popitem(last=False)

    def __contains__(self, istek_id) -> bool:
        return bool(istek_id) and istek_id in self._k
