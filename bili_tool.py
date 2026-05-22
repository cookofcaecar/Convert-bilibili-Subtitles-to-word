#!/usr/bin/env python
"""B站字幕提取 — 运行后浏览器打开，一站式操作。扫码登录自动保存 Cookie。"""
import http.server
import json
import re
import sys
import os
import io
import urllib.parse
import requests
import webbrowser
from requests.cookies import RequestsCookieJar

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PORT = 8765
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
COOKIE_FILE = os.path.join(SCRIPT_DIR, "cookie.txt")

# 全局 Session，进程生命周期内复用
session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer": "https://www.bilibili.com/",
})

# 启动时从 cookie.txt 加载已有 Cookie
if os.path.exists(COOKIE_FILE):
    try:
        with open(COOKIE_FILE, encoding="utf-8") as f:
            saved = f.read().strip()
        if saved and "SESSDATA" in saved:
            for part in saved.split(";"):
                part = part.strip()
                if "=" in part:
                    name, value = part.split("=", 1)
                    session.cookies.set(name, value, domain=".bilibili.com")
            print(f"[Cookie] 已从 cookie.txt 加载 ({len(saved)} 字符)")
    except Exception as e:
        print(f"[Cookie] 加载失败: {e}")

HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>B站字幕提取</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:'Microsoft YaHei',sans-serif;background:#f5f5f5;min-height:100vh;display:flex;justify-content:center;padding:20px}
.container{max-width:700px;width:100%}
h1{text-align:center;color:#fb7299;margin-bottom:24px;font-size:24px}
.card{background:#fff;border-radius:12px;padding:24px;margin-bottom:16px;box-shadow:0 2px 8px rgba(0,0,0,.06)}
label{display:block;font-weight:700;margin-bottom:8px;color:#333}
input[type=text]{width:100%;padding:10px 14px;border:2px solid #e0e0e0;border-radius:8px;font-size:14px;outline:none;transition:border .2s}
input[type=text]:focus{border-color:#fb7299}
.cookie-status{padding:8px 14px;border-radius:8px;font-size:13px;margin-bottom:12px}
.cookie-ok{background:#e8f5e9;color:#2e7d32}
.cookie-bad{background:#fff3e0;color:#e65100}
.btn{display:inline-block;padding:12px 32px;border:none;border-radius:8px;font-size:15px;font-weight:700;cursor:pointer;transition:all .2s}
.btn-primary{background:#fb7299;color:#fff;width:100%}
.btn-primary:hover{background:#e86188}
.btn-primary:disabled{background:#ccc;cursor:not-allowed}
.btn-sm{padding:6px 16px;font-size:13px;background:#f0f0f0;color:#666;margin-top:8px}
select{padding:8px 12px;border:2px solid #e0e0e0;border-radius:8px;font-size:14px;outline:none;width:100%}
.qr-wrap{text-align:center;padding:16px}
.qr-wrap img{border:1px solid #eee;border-radius:8px}
.qr-tip{color:#999;font-size:13px;margin-top:8px}
.hidden{display:none!important}
pre{background:#f8f8f8;padding:12px;border-radius:8px;max-height:200px;overflow:auto;font-size:12px;white-space:pre-wrap}
</style>
</head>
<body>
<div class="container">
<h1>🎬 B站字幕提取</h1>

<div class="card">
 <div id="cookieState" class="cookie-status cookie-bad">🔍 检测登录状态...</div>
 <label>B站视频网址</label>
 <input type="text" id="urlInput" placeholder="https://www.bilibili.com/video/BVxxx">
 <button class="btn btn-sm" id="checkCookieBtn">重新检测</button>
</div>

<div class="card hidden" id="loginCard">
 <h3 style="margin-bottom:12px">📱 扫码登录</h3>
 <div class="qr-wrap">
  <img id="qrImg" src="" alt="QR" style="max-width:200px">
  <div class="qr-tip" id="qrTip">加载中...</div>
 </div>
</div>

<div class="card hidden" id="pageCard">
 <label>选择分P</label>
 <select id="pageSelect"></select>
</div>

<div style="text-align:center;margin:16px 0">
 <button class="btn btn-primary" id="fetchBtn" disabled>获取字幕 → 下载 Word</button>
</div>

<div class="card hidden" id="logCard"><pre id="log"></pre></div>
</div>

<script>
const $=s=>document.getElementById(s);
const API='/api/proxy?url=';
function log(msg){const e=$('log');e.textContent+=msg+'\n';e.parentElement.classList.remove('hidden');e.scrollTop=e.scrollHeight}
async function api(u){const r=await fetch(API+encodeURIComponent(u));const t=await r.text();try{return JSON.parse(t)}catch(e){throw new Error('服务器错误: '+t.slice(0,200))}}

async function checkCookie(){
 $('cookieState').textContent='检测中...';$('cookieState').className='cookie-status cookie-bad';
 try{const d=await api('https://api.bilibili.com/x/web-interface/nav');
  if(d.code===0&&d.data.isLogin){$('cookieState').textContent='✅ 已登录: '+d.data.uname;$('cookieState').className='cookie-status cookie-ok';$('fetchBtn').disabled=false;$('loginCard').classList.add('hidden');return}
 }catch(e){console.error(e)}
 $('cookieState').textContent='❌ 未登录，请扫码';$('cookieState').className='cookie-status cookie-bad';$('fetchBtn').disabled=true;$('loginCard').classList.remove('hidden');startQr()
}

async function startQr(){
 try{const d=await api('https://passport.bilibili.com/x/passport-login/web/qrcode/generate');
  if(d.code!==0)return log('二维码生成失败');
  const k=d.data.qrcode_key;
  $('qrImg').src='/api/qr?data='+encodeURIComponent(d.data.url);
  $('qrTip').textContent='请用 B站 App 扫码确认';
  (async function poll(){const r=await api(`https://passport.bilibili.com/x/passport-login/web/qrcode/poll?qrcode_key=${k}`);
   if(r.data.code===0){$('qrTip').textContent='✅ 登录成功！';setTimeout(checkCookie,800);return}
   if(r.data.code===86038){$('qrTip').textContent='过期，刷新中...';return startQr()}
   if(r.data.code===86090)$('qrTip').textContent='已扫描，手机上确认...';
   setTimeout(poll,2000)})();
 }catch(e){log('登录出错: '+e)}
}

let vinfo=null;

async function doFetch(bvid,pi){
 const pg=vinfo.pages[pi];const cid=pg.cid;
 log(`使用 P${pg.page}: ${pg.part} (cid=${cid})`);
 log('获取字幕列表...');
 const player=await api(`https://api.bilibili.com/x/player/v2?bvid=${bvid}&cid=${cid}`);
 const subs=player.data?.subtitle?.subtitles||[];
 if(!subs.length){log('该视频没有 CC/AI 字幕');return}
 log(`找到 ${subs.length} 个字幕轨道:`);subs.forEach(s=>log(`  [${s.lan}] ${s.lan_doc}`));
 const priority=['zh-Hans','zh-CN','zh','ai-zh','zh-Hant','zh-TW'];
 let sub=subs.find(s=>priority.includes(s.lan))||subs[0];
 log('使用: ['+sub.lan+'] '+sub.lan_doc);
 let u=sub.subtitle_url;if(u.startsWith('//'))u='https:'+u;
 log('下载字幕...');const sd=await api(u);const body=sd.body||[];
 log(`共 ${body.length} 条字幕，生成文档...`);
 const r=await fetch('/api/docx',{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify({title:vinfo.title,part:pg.part,lan:sub.lan_doc,
   filename:(vinfo.pages.length>1?vinfo.title+'_P'+pg.page:vinfo.title),
   segments:body.map(x=>({from:x.from,to:x.to,content:x.content}))})});
 if(r.ok){const b=await r.blob();const a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='subtitle.docx';a.click();log('✅ 下载完成！')}
 else log('生成失败')
}

$('fetchBtn').onclick=async()=>{
 const url=$('urlInput').value.trim();if(!url)return alert('请输入网址');
 const bv=url.match(/BV[a-zA-Z0-9]{10}/);if(!bv)return alert('未识别 BV 号');
 $('fetchBtn').disabled=true;$('fetchBtn').textContent='⏳ ...';log('获取视频信息...');
 try{const v=await api(`https://api.bilibili.com/x/web-interface/view?bvid=${bv[0]}`);
  if(v.code!==0){log('获取失败: '+v.message);return}
  vinfo=v.data;log('标题: '+vinfo.title);log('分P: '+vinfo.pages.length);
  if(vinfo.pages.length>1){let o='';vinfo.pages.forEach((p,i)=>{o+=`<option value="${i}">P${p.page}: ${p.part} (${p.duration}秒)</option>`});$('pageSelect').innerHTML=o;$('pageCard').classList.remove('hidden')}
  const pi=vinfo.pages.length>1?parseInt($('pageSelect').value):0;await doFetch(bv[0],pi)
 }catch(e){log('错误: '+e)}
 $('fetchBtn').disabled=false;$('fetchBtn').textContent='获取字幕 → 下载 Word';
};
$('checkCookieBtn').onclick=checkCookie;
checkCookie();
</script>
</body>
</html>"""


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass  # 静默日志

    def do_GET(self):
        if self.path == "/" or self.path == "/index.html":
            self._serve_html()
        elif self.path.startswith("/api/qr"):
            self._qr()
        elif self.path.startswith("/api/proxy"):
            self._proxy()
        else:
            super().do_GET()

    def do_POST(self):
        if self.path == "/api/docx":
            self._docx()
        else:
            self.send_error(404)

    def _serve_html(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(HTML.encode("utf-8"))

    def _qr(self):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        data = qs.get("data", [""])[0]
        if not data:
            self.send_error(400)
            return
        import qrcode
        img = qrcode.make(data)
        buf = io.BytesIO()
        img.save(buf, "PNG")
        buf.seek(0)
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.end_headers()
        self.wfile.write(buf.getvalue())

    def _proxy(self):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        target = qs.get("url", [None])[0]
        if not target:
            self._json_resp(400, {"error": True, "message": "Missing url"})
            return

        try:
            resp = session.get(target, timeout=15)
            body = resp.text

            # 登录成功后保存 Cookie
            if "passport" in target and "poll" in target:
                try:
                    j = json.loads(body)
                    if j.get("data", {}).get("code") == 0:
                        self._save_cookies()
                except Exception:
                    pass

            self.send_response(resp.status_code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body.encode("utf-8"))
        except Exception as e:
            self._json_resp(502, {"error": True, "message": str(e)})

    def _json_resp(self, code, data):
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode("utf-8"))

    def _save_cookies(self):
        parts = []
        for c in session.cookies:
            parts.append(f"{c.name}={c.value}")
        if parts:
            cookie_str = "; ".join(parts)
            with open(COOKIE_FILE, "w", encoding="utf-8") as f:
                f.write(cookie_str)
            print(f"[Cookie] 已保存至 cookie.txt ({len(cookie_str)} 字符)")

    def _docx(self):
        from docx import Document
        from docx.shared import Pt, RGBColor
        from docx.enum.text import WD_PARAGRAPH_ALIGNMENT

        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length))

        doc = Document()
        style = doc.styles["Normal"]
        style.font.name = "Microsoft YaHei"

        p = doc.add_paragraph()
        p.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER
        run = p.add_run(body["title"])
        run.bold = True
        run.size = Pt(20)

        doc.add_paragraph("─" * 50)
        p = doc.add_paragraph(f"分P: {body.get('part','')}  |  字幕: {body.get('lan','')}  |  {len(body['segments'])} 条")
        p.alignment = WD_PARAGRAPH_ALIGNMENT.CENTER

        doc.add_heading("字幕（带时间轴）", level=2)
        for seg in body["segments"]:
            f, t = seg["from"], seg["to"]
            ts = f"{int(f//3600):02d}:{int(f%3600//60):02d}:{f%60:05.2f} --> {int(t//3600):02d}:{int(t%3600//60):02d}:{t%60:05.2f}"
            p = doc.add_paragraph()
            run = p.add_run(f"[{ts}]")
            run.size = Pt(8)
            run.font.color.rgb = RGBColor(150, 150, 150)
            doc.add_paragraph(seg["content"])

        doc.add_page_break()
        doc.add_heading("字幕（纯文本）", level=2)
        doc.add_paragraph("\n".join(s["content"] for s in body["segments"]))

        buf = io.BytesIO()
        doc.save(buf)
        buf.seek(0)

        safe = re.sub(r'[\\/*?:"<>|]', '', body.get("filename", "subtitle"))
        self.send_response(200)
        self.send_header("Content-Type", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{urllib.parse.quote(safe)}.docx")
        self.end_headers()
        self.wfile.write(buf.getvalue())


def main():
    print(f"\n🎬 B站字幕提取工具")
    print(f"浏览器打开: http://localhost:{PORT}\n按 Ctrl+C 退出\n")
    server = http.server.HTTPServer(("127.0.0.1", PORT), Handler)
    webbrowser.open(f"http://localhost:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已退出")


if __name__ == "__main__":
    main()
