C=40075.0
# id, 名稱, km/h, 螢幕速度字, 旁白
R=[
("intro","",0,"","How long would it take to circle the whole planet? Same track, sixteen racers, from a snail to a beam of light. One lap is forty thousand kilometers. Go."),
("snail","GARDEN SNAIL",0.048,"0.048 km/h","A garden snail crawls about fifty meters an hour. If it never slept, one lap would take around ninety-five years."),
("fogg","PHILEAS FOGG, 1872 NOVEL",C/(80*24),"80 days (Jules Verne)","In eighteen seventy-two, Jules Verne sent Phileas Fogg around the world in eighty days, by train and steamer. Even in fiction, that sounded impossible."),
("sprint","FASTEST HUMAN SPRINT",44.72,"44.72 km/h","The fastest sprint ever measured is almost forty-five kilometers an hour. Hold that pace without stopping, and you're home in thirty-seven days."),
("nautilus","THE NAUTILUS, 1870 NOVEL",50*1.609344,"50 mph (Captain Nemo)","Captain Nemo claimed fifty miles an hour for the Nautilus. The most famous submarine in fiction finishes in twenty-one days."),
("cheetah","CHEETAH",104,"104 km/h","A cheetah can hit one hundred and four. Real ones give up after a few hundred meters. This one never gets tired: sixteen days."),
("falcon","PEREGRINE FALCON, DIVING",389,"389 km/h","Now look up. A peregrine falcon in a dive was recorded at three hundred and eighty-nine. Four days and seven hours."),
("nerve","A SIGNAL IN YOUR NERVES",432,"120 m/s","This one is inside you. Your fastest nerve signals travel a hundred and twenty meters every second, so a thought just beat the falcon."),
("maglev","MAGLEV TRAIN RECORD",603,"603 km/h","A Japanese maglev train floats above its track. Its record is six hundred and three. One lap in under three days."),
("ssc","SUPERSONIC CAR RECORD",1227.985,"1,228 km/h","In nineteen ninety-seven, a car broke the sound barrier on land. Two jet engines, one driver, thirty-three hours."),
("sr71","SR-71 BLACKBIRD RECORD",3529.6,"3,530 km/h","The Blackbird, over three times the speed of sound. Breakfast at home, once around the planet, and back in eleven hours."),
("iss","SPACE STATION",27600,"27,600 km/h","Air is slowing us down, so let's leave it behind. The space station covers one lap's distance in under an hour and a half."),
("shell","VERNE'S MOON SHELL, 1865 NOVEL",12000*0.9144*3.6,"12,000 yards per second","Here's the strange part. In eighteen sixty-five, Verne wrote about a shell fired at the moon. Its lap: sixty minutes, fifty-two seconds."),
("apollo","APOLLO 10, REAL",39897,"39,897 km/h","A century later, Apollo 10 really came home from the moon. Its lap: sixty minutes, sixteen seconds. Fiction missed by just thirty-six seconds."),
("parker","PARKER SOLAR PROBE",692000,"692,000 km/h","The fastest thing humans ever built fell past the sun in twenty twenty-four. The Parker Solar Probe needs three and a half minutes."),
("fiber","AN AI'S ANSWER IN GLASS FIBER",204500*3600,"204,500 km/s","But this has no mass at all. An answer from an AI, sent as light through glass fiber, laps the planet in a fifth of a second."),
("light","LIGHT",299792.458*3600,"299,792 km/s","And nothing beats light in empty space. What you're watching now is real time. Seven and a half laps, every single second."),
("outro","","","","From ninety-five years, to the blink of an eye. Same planet, same lap. So who should race next?"),
]
def lap(k):
    s=C/k*3600
    if s>=86400*365*2: return f"{s/86400/365.25:.0f} years"
    if s>=86400*10: return f"{s/86400:.0f} days"
    if s>=86400*2: d=int(s//86400); return f"{d} days {round((s-d*86400)/3600)} h"
    if s>=36000: return f"{int(s//3600)} h {int(s%3600//60)} min"
    if s>=1: m=int(s//60); return (f"{m//60} h {m%60} min {s%60:.0f} s" if m>=60 and s>4000 else f"{m} min {s%60:.0f} s")
    return f"{s:.3f} s"
if __name__=="__main__":
    for r in R:
        if r[1]: print(r[0],round(r[2],3),lap(r[2]),len(r[4].split()))
