import json, websockets
URL="wss://api.derivws.com/trading/v1/options/ws/public"
SYMBOLS={"XAUUSD":"frxXAUUSD","XAGUSD":"frxXAGUSD","BTCUSD":"cryBTCUSD","ETHUSD":"cryETHUSD",
"NAS100":"OTC_NDX","US30":"OTC_DJI","S&P500":"OTC_SPC","JP225":"OTC_N225","V10":"R_10","V25":"R_25",
"V50":"R_50","V75":"R_75","V100":"R_100","STEP":"stpRNG","AUDUSD":"frxAUDUSD","GBPJPY":"frxGBPJPY",
"USDJPY":"frxUSDJPY","USDCAD":"frxUSDCAD","GBPUSD":"frxGBPUSD"}
def connect(): return websockets.connect(URL,open_timeout=20,max_size=8_000_000)
async def candles(ws,name,granularity,count,start=None):
    q=dict(ticks_history=SYMBOLS[name],style="candles",granularity=granularity,count=count,end="latest")
    if start: q["start"]=start
    await ws.send(json.dumps(q)); m=json.loads(await ws.recv())
    if "error" in m: raise RuntimeError(m["error"].get("message"))
    return [{k:float(v) if k!="epoch" else int(v) for k,v in x.items()} for x in m.get("candles",[])]
