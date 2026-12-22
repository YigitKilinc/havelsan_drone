import sys,time,json,rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data as Q
from std_msgs.msg import String
from drone_interfaces.msg import Feedback,CommandList
from px4_msgs.msg import VehicleLocalPosition
rclpy.init();n=Node('uctan_uca_deneme');t0=time.time();p=[None];son=[0.];fb=[]
def yaz(*a):print(f'{time.time()-t0:6.1f}',*a,flush=True)
def f(m):fb.append((time.time(),m.durum));yaz('   GERİ',m.durum,'|',m.mesaj)
def l(m):p[0]=m
n.create_subscription(Feedback,'/drone/feedback',f,10);n.create_subscription(VehicleLocalPosition,'/fmu/out/vehicle_local_position',l,Q)
n.create_subscription(VehicleLocalPosition,'/fmu/out/vehicle_local_position_v1',l,Q)
n.create_subscription(CommandList,'/drone/command',lambda m:yaz('   KOMUT',[(a.komut,a.yon,round(a.metre,2),a.derece,a.saniye) for a in m.adimlar]),10)
pub=n.create_publisher(String,'/voice/text',10)
def bekle(s):
  b=time.time()
  while time.time()-b<s: rclpy.spin_once(n,timeout_sec=.05)
def konum():
  m=p[0];return None if m is None else dict(k=round(m.x,1),d=round(m.y,1),yuk=round(-m.z,1),yon=round(m.heading*57.3))
b=time.time()
while p[0] is None or not p[0].xy_global:
  bekle(1)
  if time.time()-b>90: yaz('PX4 konumu gelmedi',konum());sys.exit(1)
bekle(8);yaz('hazır',konum())
for c,s in [("kalk ve on metreye çık",22),("sıfır virgül sekiz metre geriye çekil",8),("on beş metre ileri git",12),("eksi beş metre yüksel",4),("saat yönünün tersine doksan derece dön",9),("kırk metre ileri git",3),("frenle",7),("sağa dönmeden beş metre ilerle",9),("acil iniş yap",30)]:
  yaz('>>',c,konum());pub.publish(String(data=c));bekle(s);yaz('<<',konum())
