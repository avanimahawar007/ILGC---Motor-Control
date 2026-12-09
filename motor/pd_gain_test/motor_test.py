target = 977
speed = 0
Kp = 15.0
Kd = 3.0
t=0.0
speedL = []

for i in range(0,target):
    t += 0.1
    difference = target - i
    derror = difference/(t- (t-0.1))
    speed = Kp * (difference/target) * 15.0 + 5.0 + Kd * derror
    speedL.append(speed)
print(min(speedL))





