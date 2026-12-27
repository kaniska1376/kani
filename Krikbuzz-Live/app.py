import os, sqlite3, time, threading, random, json, re, secrets
from functools import wraps
from flask import Flask, request, jsonify, send_from_directory
from flask_sock import Sock
from werkzeug.security import generate_password_hash, check_password_hash
import jwt

app = Flask(__name__, static_folder="static")
sock = Sock(app)
SECRET = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
DB = os.environ.get("DB_PATH", "krikbuzz.db")
lock = threading.Lock()
def db():
    c = sqlite3.connect(DB, timeout=15)
    c.row_factory = sqlite3.Row
    return c
def init():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,email TEXT UNIQUE,password TEXT,name TEXT,role TEXT);
        CREATE TABLE IF NOT EXISTS balls(seq INTEGER PRIMARY KEY AUTOINCREMENT, innings INTEGER, over_no INTEGER, ball INTEGER, runs INTEGER);
        CREATE TABLE IF NOT EXISTS predictions(user_id INTEGER,innings INTEGER,over_no INTEGER,bucket TEXT, PRIMARY KEY(user_id,innings,over_no));
        CREATE TABLE IF NOT EXISTS chat(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER,text TEXT,ts REAL);
        """)
init()
def token(u):
    return jwt.encode({"sub":str(u["id"]),"role":u["role"],"exp":int(time.time())+86400},SECRET,algorithm="HS256")
def auth(f):
    @wraps(f)
    def wrapped(*a,**kw):
        try:
            t=request.headers.get("Authorization","").split(" ",1)[1]
            p=jwt.decode(t,SECRET,algorithms=["HS256"])
            request.uid=int(p["sub"]); request.role=p["role"]
        except Exception:
            return jsonify(error="Authentication required"),401
        return f(*a,**kw)
    return wrapped
@app.post("/api/auth/signup")
def signup():
    d=request.get_json(silent=True) or {}
    email=str(d.get("email","")).strip().lower(); pw=str(d.get("password","")); name=str(d.get("name","")).strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",email) or len(pw)<8 or not name or len(name)>60:
        return jsonify(error="Valid email, name and 8-character password required"),400
    role="fan"  # Public signup never grants administrative privileges.
    try:
        with db() as c:
            cur=c.execute("INSERT INTO users(email,password,name,role) VALUES(?,?,?,?)",(email,generate_password_hash(pw),name,role))
            u={"id":cur.lastrowid,"role":role,"name":name}
    except sqlite3.IntegrityError: return jsonify(error="Email already registered"),409
    return jsonify(token=token(u),name=name,role=role),201
@app.post("/api/auth/login")
def login():
    d=request.get_json(silent=True) or {}
    with db() as c: u=c.execute("SELECT * FROM users WHERE email=?",(str(d.get("email","")).lower(),)).fetchone()
    if not u or not check_password_hash(u["password"],str(d.get("password",""))): return jsonify(error="Invalid credentials"),401
    return jsonify(token=token(u),name=u["name"],role=u["role"])
def tick():
    with lock, db() as c:
        n=c.execute("SELECT count(*) FROM balls").fetchone()[0]
        innings=n//120+1; over=(n%120)//6; ball=n%6+1
        runs=random.choices([0,1,2,3,4,6],[28,32,13,3,17,7])[0]
        c.execute("INSERT INTO balls(innings,over_no,ball,runs) VALUES(?,?,?,?)",(innings,over,ball,runs))
def loop():
    while True:
        time.sleep(3)
        tick()
if os.environ.get("DISABLE_SIMULATOR")!="1":
    threading.Thread(target=loop,daemon=True).start()
@app.get("/api/health")
def health(): return jsonify(status="ok")
@app.get("/api/matches")
def matches(): return jsonify(matches=[{"id":"demo","name":"India vs Australia","format":"T20","status":"Live"}])
@app.get("/api/matches/<mid>/balls")
def balls(mid):
    if mid!="demo": return jsonify(error="Not found"),404
    try: since=max(0,int(request.args.get("since",0)))
    except ValueError: return jsonify(error="Invalid since"),400
    with db() as c: rows=c.execute("SELECT * FROM balls WHERE seq>? ORDER BY seq",(since,)).fetchall()
    return jsonify(balls=[dict(r) for r in rows])
@sock.route("/ws")
def ws(socket):
    if request.args.get("matchId")!="demo": return
    try: since=max(0,int(request.args.get("since",0)))
    except ValueError: return
    try:
        while True:
            with db() as c:
                rows=c.execute("SELECT * FROM balls WHERE seq>? ORDER BY seq",(since,)).fetchall()
            for r in rows:
                socket.send(json.dumps({"type":"ball","ball":dict(r)})); since=r["seq"]
            time.sleep(0.25)
    except Exception: return
def bucket(n): return "0-5" if n<=5 else "6-10" if n<=10 else "11+"
@app.post("/api/matches/<mid>/predictions")
@auth
def predict(mid):
    if mid!="demo": return jsonify(error="Not found"),404
    d=request.get_json(silent=True) or {}
    i=d.get("innings"); o=d.get("over"); b=d.get("bucket")
    if type(i)!=int or type(o)!=int or i<1 or o not in range(20) or b not in ["0-5","6-10","11+"]: return jsonify(error="Invalid prediction"),400
    with lock, db() as c:
        n=c.execute("SELECT count(*) FROM balls").fetchone()[0]
        if (i-1)*120+o*6<n: return jsonify(error="Over already started"),409
        try: c.execute("INSERT INTO predictions VALUES(?,?,?,?)",(request.uid,i,o,b))
        except sqlite3.IntegrityError: return jsonify(error="Already predicted"),409
    return jsonify(ok=True),201
@app.get("/api/matches/<mid>/my-predictions")
@auth
def my_predictions(mid):
    if mid!="demo": return jsonify(error="Not found"),404
    with db() as c:
        rows=c.execute("SELECT innings,over_no,bucket FROM predictions WHERE user_id=? ORDER BY innings,over_no",(request.uid,)).fetchall()
    return jsonify(predictions=[dict(r) for r in rows])

@app.get("/api/matches/<mid>/leaderboard")
def leaderboard(mid):
    if mid!="demo": return jsonify(error="Not found"),404
    with db() as c:
        rows=c.execute("""SELECT u.id,u.name,p.innings,p.over_no,p.bucket,sum(b.runs) total,count(b.seq) balls
        FROM predictions p JOIN users u ON u.id=p.user_id LEFT JOIN balls b ON b.innings=p.innings AND b.over_no=p.over_no
        GROUP BY u.id,p.innings,p.over_no,p.bucket""").fetchall()
    scores={}
    for r in rows:
        scores.setdefault(r["id"],{"name":r["name"],"score":0})
        if r["balls"]==6:
            a=["0-5","6-10","11+"].index(bucket(r["total"])); b=["0-5","6-10","11+"].index(r["bucket"])
            scores[r["id"]]["score"]+=10 if a==b else 3 if abs(a-b)==1 else 0
    return jsonify(leaderboard=sorted(scores.values(),key=lambda x:-x["score"]))
@app.get("/api/matches/<mid>/chat")
def chat_read(mid):
    if mid!="demo": return jsonify(error="Not found"),404
    with db() as c: rows=c.execute("SELECT chat.id,users.name,text,ts FROM chat JOIN users ON users.id=chat.user_id ORDER BY chat.id DESC LIMIT 50").fetchall()
    return jsonify(messages=[dict(r) for r in reversed(rows)])
@app.post("/api/matches/<mid>/chat")
@auth
def chat(mid):
    if mid!="demo": return jsonify(error="Not found"),404
    t=str((request.get_json(silent=True) or {}).get("text","")).strip()
    if not t or len(t)>300 or re.search(r"\b(fuck|shit|bitch|cunt|idiot|kill)\b",t,re.I): return jsonify(error="Message rejected by moderation"),422
    with lock, db() as c:
        n=c.execute("SELECT count(*) FROM chat WHERE user_id=? AND ts>?",(request.uid,time.time()-10)).fetchone()[0]
        if n>=5: return jsonify(error="Rate limit exceeded"),429
        c.execute("INSERT INTO chat(user_id,text,ts) VALUES(?,?,?)",(request.uid,t,time.time()))
    return jsonify(ok=True),201
@app.get("/api/matches/<mid>/insights")
def insights(mid):
    if mid!="demo": return jsonify(error="Not found"),404
    with db() as c:
        last=c.execute("SELECT * FROM balls ORDER BY seq DESC LIMIT 1").fetchone()
        if not last: return jsonify(runs=0,balls=0,rate=0,boundaries=0,dots=0,overs=[],innings=1)
        rows=c.execute("SELECT over_no,ball,runs FROM balls WHERE innings=? ORDER BY seq",(last["innings"],)).fetchall()
    total=sum(r["runs"] for r in rows)
    overs={}
    for r in rows:
        o=r["over_no"]+1
        overs[o]=overs.get(o,0)+r["runs"]
    return jsonify(innings=last["innings"],runs=total,balls=len(rows),rate=round(total*6/len(rows),2),
        boundaries=sum(r["runs"] in (4,6) for r in rows),dots=sum(r["runs"]==0 for r in rows),
        overs=[{"over":k,"runs":v} for k,v in overs.items()])

@app.post("/api/matches/<mid>/ask")
def ask(mid):
    if mid!="demo": return jsonify(error="Not found"),404
    q=str((request.get_json(silent=True) or {}).get("question","")).lower()
    with db() as c:
        r=c.execute("SELECT * FROM balls ORDER BY seq DESC LIMIT 1").fetchone()
        if not r: return jsonify(answer="No deliveries yet.")
        rows=c.execute("SELECT runs,over_no FROM balls WHERE innings=? ORDER BY seq",(r["innings"],)).fetchall()
    total=sum(x["runs"] for x in rows)
    rate=total*6/len(rows)
    if "boundar" in q or "six" in q or "four" in q:
        answer=f"Boundary breakdown: {sum(x['runs']==4 for x in rows)} fours and {sum(x['runs']==6 for x in rows)} sixes in this innings."
    elif "dot" in q:
        answer=f"There have been {sum(x['runs']==0 for x in rows)} dot balls in this innings."
    elif "rate" in q or "rr" in q:
        answer=f"Current run rate is {rate:.2f} runs per over."
    elif "last" in q or "recent" in q:
        answer="Last six deliveries: "+", ".join(str(x["runs"]) for x in rows[-6:])+" runs."
    else:
        answer=f"Innings {r['innings']}: {total} runs after {len(rows)//6}.{len(rows)%6} overs. Run rate: {rate:.2f}."
    return jsonify(answer=answer+" (Simulated match data.)")
@app.post("/api/matches/<mid>/simulate")
@auth
def simulate(mid):
    if request.role!="admin": return jsonify(error="Admin required"),403
    if mid!="demo": return jsonify(error="Not found"),404
    tick(); return jsonify(ok=True)
@app.get("/")
def index(): return send_from_directory(app.static_folder,"index.html")
if __name__=="__main__": app.run(host="0.0.0.0",port=int(os.environ.get("PORT",5000)),threaded=True)
