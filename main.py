import asyncio, hashlib, hmac, html, json, os, re, secrets, smtplib, sqlite3, ssl, time
from contextlib import asynccontextmanager
from email.message import EmailMessage
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field
from .engine import H4, scan, track
from .feed import SYMBOLS, connect, candles

ADMIN=os.getenv("ADMIN_EMAIL","themarketsolutions@gmail.com")
SECRET=os.environ["ADMIN_SECRET"]; BASE=os.getenv("BASE_URL","http://localhost:8000")
db=sqlite3.connect(os.getenv("DB_PATH","signals.db"),check_same_thread=False)
db.executescript("""create table if not exists users(id integer primary key,name,email unique,phone,code unique,until real default 0,mailed int default 0);
create table if not exists signals(symbol,epoch int,data,unique(symbol,epoch));""")
health={"last_cycle":0,"errors":{}}; hits={}
def sign(uid): return hmac.new(SECRET.encode(),str(uid).encode(),hashlib.sha256).hexdigest()

def mail(uid,name,email,phone,code):
    user=os.environ["SMTP_USER"].strip(); password="".join(os.environ["SMTP_PASS"].split())
    host=os.getenv("SMTP_HOST","smtp.gmail.com").strip(); base=BASE.strip().rstrip("/")
    m=EmailMessage(); m["From"]=user; m["To"]=ADMIN.strip(); m["Subject"]="New signal signup"
    m.set_content(f"Name: {name}\nEmail: {email}\nPhone: {phone}\nAccess code: {code}\n\nAfter payment, activate 30 days:\n{base}/admin?id={uid}&key={sign(uid)}")
    tls=ssl.create_default_context()
    for port in (587,465):
        try:
            server=smtplib.SMTP_SSL(host,port,timeout=20,context=tls) if port==465 else smtplib.SMTP(host,port,timeout=20)
            with server as s:
                if port==587: s.starttls(context=tls)
                s.login(user,password); s.send_message(m)
            return
        except OSError:
            if port==465: raise
def flush():
    for row in db.execute("select id,name,email,phone,code from users where mailed=0").fetchall():
        try: mail(*row); db.execute("update users set mailed=1 where id=?",(row[0],)); db.commit()
        except Exception as e: health["errors"]["email"]=type(e).__name__; return
    health["errors"].pop("email",None)

async def cycle():
    async with connect() as ws:
        for name in SYMBOLS:
            try:
                now=time.time()
                c=[x for x in await candles(ws,name,H4,600) if x["epoch"]+H4<=now]  # closed candles only
                for s in scan(c):
                    if now-(s["epoch"]+H4)<1800:  # never publish a stale entry
                        s["seen"]=s["epoch"]+H4-60
                        db.execute("insert or ignore into signals values(?,?,?)",(name,s["epoch"],json.dumps(s)))
                for rid,data in db.execute("select rowid,data from signals where symbol=?",(name,)).fetchall():
                    s=json.loads(data)
                    if s.get("status")=="closed": continue
                    m1=await candles(ws,name,60,5000,s["seen"]+60)
                    track(s,[x for x in m1 if x["epoch"]>s["seen"] and x["epoch"]+60<=time.time()])
                    db.execute("update signals set data=? where rowid=?",(json.dumps(s),rid))
                db.commit(); health["errors"].pop(name,None)
            except RuntimeError as e: health["errors"][name]=str(e)
    health["last_cycle"]=int(time.time())
async def worker():
    while True:
        try: await asyncio.wait_for(cycle(),120); health["errors"].pop("feed",None)
        except Exception as e: health["errors"]["feed"]=type(e).__name__
        await asyncio.to_thread(flush); await asyncio.sleep(60)
@asynccontextmanager
async def life(app):
    t=asyncio.create_task(worker()); yield; t.cancel()
app=FastAPI(lifespan=life,docs_url=None,redoc_url=None)

class Signup(BaseModel):
    name:str=Field(min_length=3,max_length=80); email:str=Field(max_length=120); phone:str=Field(max_length=25)
@app.post("/api/signup")
def signup(u:Signup,request:Request):
    ip=request.client.host; hits[ip]=[t for t in hits.get(ip,[]) if time.time()-t<3600]
    if len(hits[ip])>=5: raise HTTPException(429,"Too many attempts. Try again later.")
    hits[ip].append(time.time())
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",u.email) or not re.fullmatch(r"\+?[\d\s-]{7,20}",u.phone):
        raise HTTPException(422,"Check your email and phone number.")
    code=secrets.token_urlsafe(9)
    try: db.execute("insert into users(name,email,phone,code) values(?,?,?,?)",(u.name.strip(),u.email.lower(),u.phone,code)); db.commit()
    except sqlite3.IntegrityError: raise HTTPException(409,"This email is already registered. Contact us for your code.")
    return {"code":code}
@app.get("/api/signals")
def signals(x_code:str=Header("")):
    if not db.execute("select 1 from users where code=? and until>?",(x_code,time.time())).fetchone():
        raise HTTPException(403,"This code is not active yet, or has expired.")
    return [dict(json.loads(d),symbol=s) for s,d in db.execute("select symbol,data from signals order by epoch desc limit 50")]
def check(id,key):
    if not hmac.compare_digest(key,sign(id)): raise HTTPException(403)
    row=db.execute("select name,email from users where id=?",(id,)).fetchone()
    if not row: raise HTTPException(404)
    return html.escape(f"{row[0]} ({row[1]})")
@app.get("/admin",response_class=HTMLResponse)
def admin(id:int,key:str): return f"<p>{check(id,key)}</p><form method=post action='/admin?id={id}&key={html.escape(key)}'><button>Activate 30 days</button></form>"
@app.post("/admin",response_class=HTMLResponse)
def activate(id:int,key:str):
    who=check(id,key); db.execute("update users set until=max(until,?)+2592000 where id=?",(time.time(),id)); db.commit()
    return f"Activated: {who}"
@app.get("/api/health")
def status(): return health
@app.get("/")
def home(): return FileResponse("index.html")
