"""Consolidation Concept. Bearish logic only; buys are the same logic on mirrored prices."""
H4 = 14400
def mirror(c): return [dict(epoch=x["epoch"],open=-x["open"],close=-x["close"],high=-x["low"],low=-x["high"]) for x in c]
def atr(c,i):
    a=max(1,i-13)
    return sum(max(c[k]["high"],c[k-1]["close"])-min(c[k]["low"],c[k-1]["close"]) for k in range(a,i+1))/(i-a+1)
def block(c,i):
    """Bearish order block completed by the close of candle i: (start, low, high)."""
    for j in range(i-1,max(-1,i-4),-1):
        if c[j]["close"]>c[j]["open"]:
            lo=c[j]["low"]
            if c[i]["close"]<lo and all(c[k]["close"]>=lo for k in range(j+1,i)):
                return j,lo,max(x["high"] for x in c[j:i+1])
            return None
def sells(c):
    zones,out=[],[]
    for i in range(15,len(c)):
        x,a,ob,used=c[i],atr(c,i),block(c,i),False
        for z in zones[:]:
            if x["close"]>z["hi"] or i-z["i"]>200: zones.remove(z); continue
            if not z["left"]:
                z["left"]=x["close"]<z["lo"]-1.5*a; continue
            if z["back"] is None:
                if x["high"]<z["lo"]: continue
                z["back"],z["top"]=i,x["high"]
            z["top"]=max(z["top"],x["high"])
            if ob and ob[0]>=z["back"]-1 and ob[2]>=z["lo"] and ob[1]<=z["hi"]:
                sl=max(z["hi"],ob[2],z["top"])+0.1*a
                out.append(dict(epoch=x["epoch"],entry=x["close"],sl=sl)); zones.remove(z); used=True
        if ob and not used and ob[2]>=max(y["high"] for y in c[max(0,ob[0]-10):i+1]):
            if not any(ob[1]<=z["hi"] and ob[2]>=z["lo"] for z in zones):
                zones.append(dict(i=i,lo=ob[1],hi=ob[2],left=False,back=None,top=ob[2]))
    return out
def scan(c):
    out=[]
    for side,data in ((-1,c),(1,mirror(c))):
        for s in sells(data):
            e,sl=(s["entry"],s["sl"]) if side<0 else (-s["entry"],-s["sl"])
            r=abs(e-sl)
            out.append(dict(epoch=s["epoch"],side=side,entry=e,sl=sl,tp1=e+side*2*r,tp2=e+side*3*r))
    return sorted(out,key=lambda s:s["epoch"])
def track(s,candles):
    """Updates s. Stop is checked first. At 1.7R the stop moves to +0.9R; final target 3R."""
    d,e,r=s["side"],s["entry"],abs(s["entry"]-s["sl"])
    s.setdefault("stop",s["sl"]); s.setdefault("status","open")
    for x in candles:
        if s["status"]=="closed": break
        s["seen"]=x["epoch"]
        bad,good=(x["low"],x["high"]) if d>0 else (x["high"],x["low"])
        if d*(bad-s["stop"])<=0: s.update(status="closed",result=round(d*(s["stop"]-e)/r,2)); continue
        run=d*(good-e)/r
        if run>=3: s.update(status="closed",result=3.0); continue
        if run>=1.7: s.update(status="secured",stop=e+d*0.9*r)
        if run>=2: s["tp1_hit"]=True
    return s
