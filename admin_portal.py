"""Shared teacher home, song entry, backups, and system status."""

from __future__ import annotations

import json
import os
import time
from collections import defaultdict
from functools import wraps
from urllib.parse import urlencode

from flask import (
    Blueprint,
    abort,
    make_response,
    redirect,
    render_template_string,
    request,
)

from admin_auth import (
    clear_teacher_cookie,
    password_ok,
    set_teacher_cookie,
    teacher_session_ok,
)


_failed_logins = defaultdict(list)


def _notice_redirect(path: str, message: str):
    separator = "&" if "?" in path else "?"
    return redirect(path + separator + urlencode({"notice": message}))


BASE_STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f5f7f8;color:#202428;font-family:-apple-system,BlinkMacSystemFont,'Hiragino Sans',sans-serif}header{height:64px;background:#fff;border-bottom:1px solid #dfe3e6;display:flex;align-items:center;padding:0 22px;gap:14px}header h1{font-size:20px;margin:0}header a{color:#087f5b;text-decoration:none}header form{margin-left:auto}main{max-width:980px;margin:0 auto;padding:22px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:14px}.card{display:block;background:#fff;border:1px solid #dfe3e6;border-radius:11px;padding:18px;color:inherit;text-decoration:none}.card:hover{border-color:#75b9a2;box-shadow:0 5px 18px rgba(20,50,35,.07)}.card h2{font-size:17px;margin:0 0 7px}.card p,.muted{color:#687078;font-size:13px;line-height:1.55;margin:0}.tag{display:inline-block;font-size:10px;border-radius:10px;padding:3px 8px;background:#e8f4ef;color:#0f6e56;margin-bottom:9px}.button,button{display:inline-block;border:0;border-radius:7px;background:#087f5b;color:#fff;padding:10px 14px;font-size:14px;font-weight:700;text-decoration:none;cursor:pointer}.sub{background:#fff!important;color:#374047!important;border:1px solid #bec5c9!important}.notice{background:#e9f7f0;color:#0f6e56;border-radius:7px;padding:11px 13px;margin:0 0 15px}.error{background:#fff1f0;color:#a52b21;border-radius:7px;padding:11px 13px;margin:0 0 15px}label{display:block;font-size:13px;font-weight:700;margin:14px 0 6px}input,select,textarea{width:100%;border:1px solid #bec5c9;border-radius:7px;background:#fff;padding:10px 11px;font-size:16px}select,input{height:44px}textarea{min-height:88px;resize:vertical}.form{max-width:620px;background:#fff;border:1px solid #dfe3e6;border-radius:11px;padding:20px}.row{display:grid;grid-template-columns:1fr 1fr;gap:12px}.actions{display:flex;gap:9px;margin-top:18px;flex-wrap:wrap}.status{width:100%;border-collapse:collapse;background:#fff;border:1px solid #dfe3e6}.status th,.status td{text-align:left;padding:11px 12px;border-bottom:1px solid #edf0f1;font-size:13px}.ok{color:#087f5b;font-weight:700}.bad{color:#b42318;font-weight:700}@media(max-width:620px){main{padding:15px}.row{grid-template-columns:1fr}header{padding:0 14px}}
"""

BASE_STYLE += """
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:0 0 18px}.stat{background:#fff;border:1px solid #dfe3e6;border-radius:10px;padding:14px}.stat b{display:block;font-size:24px;margin-bottom:3px}.stat span{font-size:12px;color:#687078}.section-title{font-size:16px;margin:24px 0 10px}.pill{display:inline-block;border-radius:12px;padding:3px 8px;font-size:10px;background:#eef1f2;color:#596168}.pill.on{background:#e8f4ef;color:#0f6e56}.pill.off{background:#fff1f0;color:#a52b21}.small-table{width:100%;border-collapse:collapse;background:#fff;border:1px solid #dfe3e6}.small-table th,.small-table td{padding:10px;border-bottom:1px solid #edf0f1;text-align:left;font-size:12px;vertical-align:top}.small-table th{background:#f8faf9}.inline{display:inline}.danger{background:#fff!important;color:#a52b21!important;border:1px solid #dfb9b5!important}.warning{background:#fff8e6;color:#805400;border-radius:7px;padding:11px 13px;margin:0 0 15px}.target{background:#fff;border:1px solid #dfe3e6;border-radius:8px;padding:12px;margin:8px 0}.target b{font-size:13px}.target pre{white-space:pre-wrap;font-family:inherit;font-size:12px;color:#596168;margin:7px 0 0}.restore{border-top:1px solid #edf0f1;padding:12px 0}.restore:first-child{border-top:0}
"""

LOGIN_HTML = """<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>講師ログイン</title><style>{{style}}body{min-height:100vh;display:grid;place-items:center}.box{width:min(420px,calc(100% - 30px));background:#fff;border:1px solid #dfe3e6;border-radius:12px;padding:28px}.box h1{font-size:22px;margin:0 0 8px}</style></head><body><main class="box"><h1>講師ログイン</h1><p class="muted">日程調整・共通カルテ・曲リストを1つの画面から管理します。</p>{% if error %}<div class="error" style="margin-top:16px">{{error}}</div>{% endif %}<form method="post" action="/admin/login"><label for="password">管理用の合言葉</label><input id="password" name="password" type="password" autocomplete="current-password" autofocus required><button type="submit" style="width:100%;margin-top:16px">ログイン</button></form></main><script>(function(){ var L=[['/admin','講師ホーム'],['/admin/tasks','やること'],['/kansai/admin/panel','関西の日程'],['/kanto/admin/panel','関東の日程'],['/admin/lessons','変更・キャンセル'],['/admin/automations','自動通知'],['/admin/calendar','Googleカレンダー'],['/kanto/admin/carte','生徒カルテ'],['/kanto/admin/carte/notes','レッスン記録'],['/kanto/admin/carte/next','次回まとめ'],['/kanto/admin/carte/requests','リクエスト曲'],['/kanto/admin/carte/ranking','ランキング'],['/admin/attendance','出欠・月謝'],['/admin/songs','曲の管理'],['/admin/maintenance','状態・バックアップ']]; function go(){ var h=document.querySelector('header'); if(!h) return; if(document.getElementById('gnav')) return; var w=document.createElement('div'); w.id='gnav'; w.style.cssText='display:flex;gap:8px;align-items:center;margin-left:auto;flex-wrap:wrap'; if(!h.querySelector('a[href="/admin"]')){ var a=document.createElement('a'); a.href='/admin'; a.textContent='講師ホーム'; a.style.cssText='font-size:13px;white-space:nowrap'; w.appendChild(a); } var s=document.createElement('select'); s.setAttribute('aria-label','ページ移動'); s.style.cssText='height:34px;max-width:170px;border:1px solid var(--line,#bec5c9);border-radius:7px;padding:0 8px;font-size:13px;background:transparent;color:inherit'; var o='<option value="">ページ移動…</option>'; for(var i=0;i<L.length;i++){ o+='<option value="'+L[i][0]+'">'+L[i][1]+'</option>'; } s.innerHTML=o; s.onchange=function(){ if(s.value) location.href=s.value; }; w.appendChild(s); h.appendChild(w); h.style.display='flex'; h.style.alignItems='center'; h.style.flexWrap='wrap'; h.style.gap='10px'; } if(document.readyState==='loading'){ document.addEventListener('DOMContentLoaded',go); } else { go(); } })();</script></body></html>"""

HOME_HTML = """<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>講師ホーム</title><style>{{style}}.hero{display:flex;justify-content:space-between;align-items:end;gap:16px;margin:4px 0 20px}.hero h2{font-size:24px;margin:0 0 5px}.hero p{margin:0;color:#687078;font-size:13px}.section{margin-top:30px}.section h2{font-size:17px;margin:0 0 5px}.schedule{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.schedule-card{background:#fff;border:1px solid #dfe3e6;border-radius:13px;padding:18px}.schedule-head{display:flex;justify-content:space-between;gap:8px}.schedule-card h3{margin:0;font-size:20px}.alert,.ready{font-size:12px;font-weight:700;border-radius:999px;padding:5px 9px;white-space:nowrap}.alert{background:#fff3dd;color:#8a5900}.ready{background:#e8f4ef;color:#0f6e56}.counts{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:16px 0}.counts div{background:#f7f9f8;border-radius:8px;padding:9px}.counts b{display:block;font-size:18px}.counts span{font-size:11px;color:#687078}.buttons{display:flex;gap:8px;flex-wrap:wrap}.buttons .button{padding:9px 12px;font-size:13px}.actions-home{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}.action{display:block;background:#fff;border:1px solid #dfe3e6;border-radius:11px;padding:16px;color:inherit;text-decoration:none;min-height:130px}.action:hover{border-color:#75b9a2;box-shadow:0 5px 18px rgba(20,50,35,.07)}.action h3{font-size:16px;margin:0 0 6px}.action p{font-size:12px;line-height:1.55;color:#687078;margin:0}.stats{margin-bottom:0}.stat{border-left:4px solid #b8ddd0}.upcoming{overflow:hidden;border:1px solid #dfe3e6;border-radius:11px;background:#fff}.upcoming .small-table{border:0}@media(max-width:760px){.hero{display:block}.hero .button{display:inline-block;margin-top:12px}.schedule,.actions-home{grid-template-columns:1fr}.section{margin-top:24px}}</style></head><body><header><h1>講師ホーム</h1><form method="post" action="/admin/logout"><button class="sub">ログアウト</button></form></header><main><section class="hero"><div><h2>レッスン運用</h2><p>日程の確認から生徒管理まで、今日必要な作業をここから進められます。</p></div><a class="button sub" href="/admin/maintenance">状態・バックアップ</a></section><div class="stats"><div class="stat"><b>{{dashboard.carte.students}}</b><span>カルテ生徒</span></div><div class="stat"><b>{{dashboard.carte.next_students}}</b><span>次回曲あり</span></div><div class="stat"><b>{{dashboard.carte.open_requests}}</b><span>未対応リクエスト</span></div><div class="stat"><b>{{dashboard.carte.completed}}</b><span>実施記録</span></div></div><section class="section"><h2>やること</h2><p class="muted">未対応のリクエストや、曲リストの未入力をまとめています。</p><div class="actions-home"><a class="action" href="/admin/tasks"><span class="tag">整理</span><h3>タスクを開く</h3><p>リクエスト、動画やアーティスト名の未入力を確認します。</p></a></div></section><section class="section"><h2>日程調整</h2><p class="muted">地域ごとの回答状況を確認し、必要な対応へ進みます。</p><div class="schedule">{% for name,s in dashboard.schedules.items() %}<article class="schedule-card"><div class="schedule-head"><div><span class="tag">{{s.label}}</span><h3>{{s.label}}の日程</h3></div>{% if s.nonrespondents %}<span class="alert">未回答 {{s.nonrespondents}}人</span>{% else %}<span class="ready">回答済み</span>{% endif %}</div><div class="counts"><div><b>{{s.responded}}/{{s.members}}</b><span>回答</span></div><div><b>{{s.candidate_count}}</b><span>候補</span></div><div><b>{{s.assignment_count}}</b><span>確定枠</span></div></div><div class="buttons"><a class="button" href="/{{name}}/admin/panel">日程を開く</a><a class="button sub" href="/admin/reminders/{{name}}">リマインド</a></div></article>{% endfor %}</div></section><section class="section"><h2>日々の運用</h2><div class="actions-home"><a class="action" href="/admin/lessons"><span class="tag">日程管理</span><h3>変更・キャンセル</h3><p>確定レッスンを更新し、LINEとカレンダーへ反映します。</p></a><a class="action" href="/admin/automations"><span class="tag">自動LINE</span><h3>自動通知の設定</h3><p>未回答と前日確認の送信時刻を設定します。</p></a><a class="action" href="/admin/calendar"><span class="tag">自動同期</span><h3>Googleカレンダー</h3><p>地域別カレンダーの同期状況を確認します。</p></a></div></section><section class="section"><h2>生徒・レッスン管理</h2><div class="actions-home"><a class="action" href="/kanto/admin/carte"><span class="tag">共通</span><h3>生徒カルテ</h3><p>実施状況、やりたい曲、次回曲、生徒メモを管理します。</p></a><a class="action" href="/kanto/admin/carte/notes"><span class="tag">共通</span><h3>レッスン記録</h3><p>日付ごとのレッスンメモを全生徒まとめて確認・記入します。生徒さんのマイページにも表示されます。</p></a><a class="action" href="/kanto/carte" target="_blank" rel="noopener"><span class="tag">確認用</span><h3>生徒画面を見る</h3><p>生徒に見えている画面を開きます。LINEログインが必要です。</p></a><a class="action" href="/kanto/admin/carte/next"><span class="tag">LINE</span><h3>次回レッスンまとめ</h3><p>生徒ごとの次回曲を確認してLINEに送信します。</p></a><a class="action" href="/admin/attendance"><span class="tag">共通</span><h3>出欠・月謝</h3><p>月ごとの出席回数、欠席、月謝の状況を管理します。</p></a><a class="action" href="/admin/songs"><span class="tag">曲リスト</span><h3>曲の管理</h3><p>曲の追加、編集、非公開化、リクエスト登録を行います。</p></a><a class="action" href="/admin/maintenance"><span class="tag">安全管理</span><h3>状態確認・バックアップ</h3><p>保存状態、バックアップ、復元操作を確認します。</p></a></div></section>{% if dashboard.upcoming %}<section class="section"><h2>これからのレッスン</h2><div class="upcoming"><table class="small-table"><tr><th>地域</th><th>日時</th><th>生徒</th></tr>{% for item in dashboard.upcoming %}<tr><td><span class="tag">{{item.label}}</span></td><td>{{item.day}} {{item.time}}〜{{item.end}}</td><td>{% if item.carte_id %}<a href="/kanto/admin/carte?student={{item.carte_id}}">{{item.name}}</a>{% else %}{{item.name}}{% endif %}</td></tr>{% endfor %}</table></div></section>{% endif %}</main><script>(function(){ var L=[['/admin','講師ホーム'],['/admin/tasks','やること'],['/kansai/admin/panel','関西の日程'],['/kanto/admin/panel','関東の日程'],['/admin/lessons','変更・キャンセル'],['/admin/automations','自動通知'],['/admin/calendar','Googleカレンダー'],['/kanto/admin/carte','生徒カルテ'],['/kanto/admin/carte/notes','レッスン記録'],['/kanto/admin/carte/next','次回まとめ'],['/kanto/admin/carte/requests','リクエスト曲'],['/kanto/admin/carte/ranking','ランキング'],['/admin/attendance','出欠・月謝'],['/admin/songs','曲の管理'],['/admin/maintenance','状態・バックアップ']]; function go(){ var h=document.querySelector('header'); if(!h) return; if(document.getElementById('gnav')) return; var w=document.createElement('div'); w.id='gnav'; w.style.cssText='display:flex;gap:8px;align-items:center;margin-left:auto;flex-wrap:wrap'; if(!h.querySelector('a[href="/admin"]')){ var a=document.createElement('a'); a.href='/admin'; a.textContent='講師ホーム'; a.style.cssText='font-size:13px;white-space:nowrap'; w.appendChild(a); } var s=document.createElement('select'); s.setAttribute('aria-label','ページ移動'); s.style.cssText='height:34px;max-width:170px;border:1px solid var(--line,#bec5c9);border-radius:7px;padding:0 8px;font-size:13px;background:transparent;color:inherit'; var o='<option value="">ページ移動…</option>'; for(var i=0;i<L.length;i++){ o+='<option value="'+L[i][0]+'">'+L[i][1]+'</option>'; } s.innerHTML=o; s.onchange=function(){ if(s.value) location.href=s.value; }; w.appendChild(s); h.appendChild(w); h.style.display='flex'; h.style.alignItems='center'; h.style.flexWrap='wrap'; h.style.gap='10px'; } if(document.readyState==='loading'){ document.addEventListener('DOMContentLoaded',go); } else { go(); } })();</script></body></html>"""

SONGS_HTML = """<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>曲の管理</title><style>{{style}}</style></head><body><header><h1>曲の管理</h1><a href="/admin">講師ホームに戻る</a></header><main>{% if notice %}<div class="notice">{{notice}}</div>{% endif %}{% if error %}<div class="error">{{error}}</div>{% endif %}{% if request_item %}<div class="warning">「{{request_item.title}}」のリクエスト内容を入力しました。登録すると自動で「追加済み」になります。</div>{% endif %}<form class="form" method="post" action="/admin/songs"><input type="hidden" name="material_id" value="{{values.get('material_id','')}}"><input type="hidden" name="request_id" value="{{values.get('request_id','')}}"><h2 style="font-size:17px;margin:0">{{'曲を編集' if values.get('material_id') else '新しい曲を追加'}}</h2><p class="muted" style="margin-top:7px">曲名・楽器・形態がすべて同じ曲、または同じ動画URLがある場合は保存しません（楽器か形態が違えば同じ曲名でも保存できます）。非公開にしてもIDと過去カルテは残ります。</p><label for="title">曲名</label><input id="title" name="title" maxlength="120" value="{{values.get('title','')}}" required><div class="row"><div><label for="instrument">楽器</label><select id="instrument" name="instrument"><option value="">未設定</option>{% for v in ['ウクレレ','ギター'] %}<option value="{{v}}"{% if values.get('instrument')==v %} selected{% endif %}>{{v}}</option>{% endfor %}</select></div><div><label for="kind">形態</label><select id="kind" name="kind"><option value="">未設定</option>{% for v in ['弾き語り','ソロ弾き','メロ弾き','デュオ'] %}<option value="{{v}}"{% if values.get('kind')==v %} selected{% endif %}>{{v}}</option>{% endfor %}</select></div></div><label for="artist">アーティスト</label><input id="artist" name="artist" maxlength="120" value="{{values.get('artist','')}}"><label for="video">YouTube URL</label><input id="video" name="video" type="url" maxlength="500" value="{{values.get('video','')}}" placeholder="https://youtu.be/..."><input type="hidden" name="genre" value="{{values.get('genre','')}}"><label for="note">メモ</label><input id="note" name="note" maxlength="500" value="{{values.get('note','')}}"><div class="actions"><button type="submit">{{'変更を保存' if values.get('material_id') else '曲を追加する'}}</button>{% if values.get('material_id') %}<a class="button sub" href="/admin/songs">編集をやめる</a>{% endif %}<a class="button sub" href="/kanto/admin/carte">カルテを開く</a></div></form><h2 class="section-title">登録曲（{{materials|length}}曲）</h2><input id="songSearch" placeholder="曲名・アーティストで絞り込み" oninput="filterSongs()" style="max-width:420px;margin-bottom:10px"><table class="small-table" id="songTable"><tr><th>ID</th><th>動画</th><th>曲</th><th>分類</th><th>公開</th><th>操作</th></tr>{% for item in materials %}<tr data-search="{{(item.title+' '+item.artist)|lower}}"><td>{{item.id}}</td><td style="white-space:nowrap">{% for u in (item.video or '').split() if u[:4]=='http' %}<a class="button sub" style="padding:3px 9px;font-size:12px" href="{{u}}" target="_blank" rel="noopener noreferrer">▶ 動画{{loop.index if loop.length>1 else ''}}</a> {% endfor %}</td><td><b>{{item.title}}</b>{% if item.artist %}<br><span class="muted">{{item.artist}}</span>{% endif %}</td><td>{{item.instrument}} {{item.kind}}</td><td><span class="pill {{'on' if item.active else 'off'}}">{{'公開' if item.active else '非公開'}}</span></td><td><a class="button sub" href="/admin/songs?edit_id={{item.id}}">編集</a> <form class="inline" method="post" action="/admin/songs/visibility" onsubmit="return confirm('{{item.title}}を{{'非公開' if item.active else '再公開'}}にしますか？')"><input type="hidden" name="material_id" value="{{item.id}}"><input type="hidden" name="action" value="{{'archive' if item.active else 'publish'}}"><button class="{{'danger' if item.active else ''}}">{{'非公開' if item.active else '再公開'}}</button></form></td></tr>{% endfor %}</table><script>function filterSongs(){let q=songSearch.value.toLowerCase();songTable.querySelectorAll('tr[data-search]').forEach(r=>r.hidden=!r.dataset.search.includes(q))}</script></main><script>(function(){ var L=[['/admin','講師ホーム'],['/admin/tasks','やること'],['/kansai/admin/panel','関西の日程'],['/kanto/admin/panel','関東の日程'],['/admin/lessons','変更・キャンセル'],['/admin/automations','自動通知'],['/admin/calendar','Googleカレンダー'],['/kanto/admin/carte','生徒カルテ'],['/kanto/admin/carte/notes','レッスン記録'],['/kanto/admin/carte/next','次回まとめ'],['/kanto/admin/carte/requests','リクエスト曲'],['/kanto/admin/carte/ranking','ランキング'],['/admin/attendance','出欠・月謝'],['/admin/songs','曲の管理'],['/admin/maintenance','状態・バックアップ']]; function go(){ var h=document.querySelector('header'); if(!h) return; if(document.getElementById('gnav')) return; var w=document.createElement('div'); w.id='gnav'; w.style.cssText='display:flex;gap:8px;align-items:center;margin-left:auto;flex-wrap:wrap'; if(!h.querySelector('a[href="/admin"]')){ var a=document.createElement('a'); a.href='/admin'; a.textContent='講師ホーム'; a.style.cssText='font-size:13px;white-space:nowrap'; w.appendChild(a); } var s=document.createElement('select'); s.setAttribute('aria-label','ページ移動'); s.style.cssText='height:34px;max-width:170px;border:1px solid var(--line,#bec5c9);border-radius:7px;padding:0 8px;font-size:13px;background:transparent;color:inherit'; var o='<option value="">ページ移動…</option>'; for(var i=0;i<L.length;i++){ o+='<option value="'+L[i][0]+'">'+L[i][1]+'</option>'; } s.innerHTML=o; s.onchange=function(){ if(s.value) location.href=s.value; }; w.appendChild(s); h.appendChild(w); h.style.display='flex'; h.style.alignItems='center'; h.style.flexWrap='wrap'; h.style.gap='10px'; } if(document.readyState==='loading'){ document.addEventListener('DOMContentLoaded',go); } else { go(); } })();</script></body></html>"""


# 曲の管理画面の一覧は、曲名だけでなく楽器・形態でも探せるようにする。
SONGS_HTML = SONGS_HTML.replace(
    '<input id="songSearch" placeholder="曲名・アーティストで絞り込み" oninput="filterSongs()" style="max-width:420px;margin-bottom:10px">',
    '''<div style="display:grid;grid-template-columns:2fr 1fr 1fr;gap:12px;max-width:720px;margin-bottom:10px"><div><label for="songSearch">曲名・アーティスト</label><input id="songSearch" placeholder="曲名・アーティストで絞り込み" oninput="filterSongs()"></div><div><label for="songInstrument">楽器</label><select id="songInstrument" onchange="filterSongs()"><option value="">すべて</option><option value="ウクレレ">ウクレレ</option><option value="ギター">ギター</option></select></div><div><label for="songKind">形態</label><select id="songKind" onchange="filterSongs()"><option value="">すべて</option><option value="__unclassified__">未分類</option><option value="弾き語り">弾き語り</option><option value="ソロ弾き">ソロ弾き</option><option value="メロ弾き">メロ弾き</option><option value="デュオ">デュオ</option></select></div></div>''',
).replace(
    '<tr data-search="{{(item.title+\' \'+item.artist)|lower}}">',
    '<tr data-search="{{(item.title+\' \'+item.artist)|lower}}" data-instrument="{{item.instrument}}" data-kind="{{item.kind}}">',
).replace(
    "<script>function filterSongs(){let q=songSearch.value.toLowerCase();songTable.querySelectorAll('tr[data-search]').forEach(r=>r.hidden=!r.dataset.search.includes(q))}</script>",
    "<script>function filterSongs(){let q=songSearch.value.toLowerCase(),instrument=songInstrument.value,kind=songKind.value;songTable.querySelectorAll('tr[data-search]').forEach(r=>r.hidden=!r.dataset.search.includes(q)||(instrument&&r.dataset.instrument!==instrument)||(kind==='__unclassified__'?r.dataset.kind:kind&&r.dataset.kind!==kind))}</script>",
)

MAINTENANCE_HTML = """<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>状態確認・バックアップ</title><style>{{style}}</style></head><body><header><h1>状態確認・バックアップ</h1><a href="/admin">講師ホームに戻る</a></header><main>{% if notice %}<div class="notice">{{notice}}</div>{% endif %}<table class="status"><tr><th>項目</th><th>状態</th><th>詳細</th></tr><tr><td>データ保存</td><td class="{{'ok' if status.storage.ok else 'bad'}}">{{'正常' if status.storage.ok else 'エラー'}}</td><td>{{status.storage.backend}} {{status.storage.error}}</td></tr><tr><td>曲リスト</td><td class="{{'ok' if status.sheet.ok else 'bad'}}">{{'正常' if status.sheet.ok else 'エラー'}}</td><td>{{status.sheet.count}}曲 {{status.sheet.error}}</td></tr>{% for name,t in status.tenants.items() %}<tr><td>{{ {'kansai':'関西','kanto':'関東','online':'オンライン'}.get(name, name) }} LINE</td><td class="{{'ok' if t.line_configured else 'bad'}}">{{'設定済み' if t.line_configured else '未設定'}}</td><td>日程: {{'ON' if t.schedule_enabled else 'OFF'}} / カルテ: {{'ON' if t.carte_enabled else 'OFF'}}</td></tr>{% endfor %}<tr><td>起動維持</td><td class="{{'ok' if status.keepalive.get('enabled') else 'bad'}}">{{'ON' if status.keepalive.get('enabled') else 'OFF'}}</td><td>{% if not status.keepalive.get('configured') %}cron-job.org未設定{% elif status.keepalive.get('error') %}{{status.keepalive.get('error')}}{% else %}自動停止: {{status.keepalive.get('expires_at') or 'なし'}}{% endif %}</td></tr><tr><td>バックアップ</td><td>{{status.backup.count}}世代</td><td>最新: {{status.backup.latest_at or 'まだありません'}}</td></tr></table><div class="actions"><form method="post" action="/admin/maintenance/backup"><button>今すぐバックアップ</button></form><a class="button sub" href="/admin/maintenance/backup.json">現在のデータをダウンロード</a>{% if status.keepalive.get('configured') %}<form method="post" action="/admin/maintenance/keepalive"><input type="hidden" name="action" value="on"><button class="sub">起動維持を常時ON</button></form><form method="post" action="/admin/maintenance/keepalive"><input type="hidden" name="action" value="off"><button class="sub">起動維持をOFF</button></form>{% endif %}</div><h2 class="section-title">保存済みバックアップから復元</h2><div class="warning">復元の直前に現在データを自動保存します。誤って復元しても、その自動保存から戻せます。</div><div class="card">{% if snapshots %}{% for item in snapshots|reverse %}<div class="restore"><b>{{item.created_at}}</b><p class="muted">関西 {{item.kansai_members}}人 / 関東 {{item.kanto_members}}人{% if item.online_members %} / オンライン {{item.online_members}}人{% endif %} / カルテ記録 {{item.carte_progress}}件</p><a class="button sub" href="/admin/maintenance/restore/{{item.index}}">内容を確認して復元</a></div>{% endfor %}{% else %}<p class="muted">バックアップはまだありません。</p>{% endif %}</div></main><script>(function(){ var L=[['/admin','講師ホーム'],['/admin/tasks','やること'],['/kansai/admin/panel','関西の日程'],['/kanto/admin/panel','関東の日程'],['/admin/lessons','変更・キャンセル'],['/admin/automations','自動通知'],['/admin/calendar','Googleカレンダー'],['/kanto/admin/carte','生徒カルテ'],['/kanto/admin/carte/notes','レッスン記録'],['/kanto/admin/carte/next','次回まとめ'],['/kanto/admin/carte/requests','リクエスト曲'],['/kanto/admin/carte/ranking','ランキング'],['/admin/attendance','出欠・月謝'],['/admin/songs','曲の管理'],['/admin/maintenance','状態・バックアップ']]; function go(){ var h=document.querySelector('header'); if(!h) return; if(document.getElementById('gnav')) return; var w=document.createElement('div'); w.id='gnav'; w.style.cssText='display:flex;gap:8px;align-items:center;margin-left:auto;flex-wrap:wrap'; if(!h.querySelector('a[href="/admin"]')){ var a=document.createElement('a'); a.href='/admin'; a.textContent='講師ホーム'; a.style.cssText='font-size:13px;white-space:nowrap'; w.appendChild(a); } var s=document.createElement('select'); s.setAttribute('aria-label','ページ移動'); s.style.cssText='height:34px;max-width:170px;border:1px solid var(--line,#bec5c9);border-radius:7px;padding:0 8px;font-size:13px;background:transparent;color:inherit'; var o='<option value="">ページ移動…</option>'; for(var i=0;i<L.length;i++){ o+='<option value="'+L[i][0]+'">'+L[i][1]+'</option>'; } s.innerHTML=o; s.onchange=function(){ if(s.value) location.href=s.value; }; w.appendChild(s); h.appendChild(w); h.style.display='flex'; h.style.alignItems='center'; h.style.flexWrap='wrap'; h.style.gap='10px'; } if(document.readyState==='loading'){ document.addEventListener('DOMContentLoaded',go); } else { go(); } })();</script></body></html>"""

RESTORE_HTML = """<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>バックアップ復元</title><style>{{style}}</style></head><body><header><h1>バックアップ復元</h1><a href="/admin/maintenance">戻る</a></header><main><div class="warning"><b>{{snapshot.created_at}}</b> の状態へ戻します。現在の状態は実行直前に自動保存されます。</div><div class="card"><p>関西メンバー {{snapshot.kansai_members}}人<br>関東メンバー {{snapshot.kanto_members}}人<br>カルテ記録 {{snapshot.carte_progress}}件</p><form method="post"><button class="danger" onclick="return confirm('このバックアップへ復元しますか？')">この状態へ復元する</button> <a class="button sub" href="/admin/maintenance">キャンセル</a></form></div></main><script>(function(){ var L=[['/admin','講師ホーム'],['/admin/tasks','やること'],['/kansai/admin/panel','関西の日程'],['/kanto/admin/panel','関東の日程'],['/admin/lessons','変更・キャンセル'],['/admin/automations','自動通知'],['/admin/calendar','Googleカレンダー'],['/kanto/admin/carte','生徒カルテ'],['/kanto/admin/carte/notes','レッスン記録'],['/kanto/admin/carte/next','次回まとめ'],['/kanto/admin/carte/requests','リクエスト曲'],['/kanto/admin/carte/ranking','ランキング'],['/admin/attendance','出欠・月謝'],['/admin/songs','曲の管理'],['/admin/maintenance','状態・バックアップ']]; function go(){ var h=document.querySelector('header'); if(!h) return; if(document.getElementById('gnav')) return; var w=document.createElement('div'); w.id='gnav'; w.style.cssText='display:flex;gap:8px;align-items:center;margin-left:auto;flex-wrap:wrap'; if(!h.querySelector('a[href="/admin"]')){ var a=document.createElement('a'); a.href='/admin'; a.textContent='講師ホーム'; a.style.cssText='font-size:13px;white-space:nowrap'; w.appendChild(a); } var s=document.createElement('select'); s.setAttribute('aria-label','ページ移動'); s.style.cssText='height:34px;max-width:170px;border:1px solid var(--line,#bec5c9);border-radius:7px;padding:0 8px;font-size:13px;background:transparent;color:inherit'; var o='<option value="">ページ移動…</option>'; for(var i=0;i<L.length;i++){ o+='<option value="'+L[i][0]+'">'+L[i][1]+'</option>'; } s.innerHTML=o; s.onchange=function(){ if(s.value) location.href=s.value; }; w.appendChild(s); h.appendChild(w); h.style.display='flex'; h.style.alignItems='center'; h.style.flexWrap='wrap'; h.style.gap='10px'; } if(document.readyState==='loading'){ document.addEventListener('DOMContentLoaded',go); } else { go(); } })();</script></body></html>"""

REMINDERS_HTML = """<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{{label}} リマインド</title><style>{{style}}</style></head><body><header><h1>{{label}} リマインド</h1><a href="/admin">講師ホームに戻る</a></header><main>{% if notice %}<div class="notice">{{notice}}</div>{% endif %}<p class="muted">現在の対象者と本文です。自動通知は設定時刻に送られ、必要なときはここから手動送信もできます。</p>{% for preview in previews %}<section class="card" style="margin-top:14px"><h2>{{preview.label}}（{{preview.targets|length}}人）</h2>{% if preview.targets %}{% for target in preview.targets %}<div class="target"><b>{{target.display_name or '名前未登録'}}</b><pre>{{target.text}}</pre></div>{% endfor %}<form method="post" action="/admin/reminders/{{tenant}}/{{preview.kind}}" onsubmit="return confirm('{{preview.targets|length}}人に送信しますか？')"><button>{{preview.targets|length}}人に今すぐLINE送信</button></form>{% else %}<p class="muted">現在、送信対象はいません。</p>{% endif %}</section>{% endfor %}</main><script>(function(){ var L=[['/admin','講師ホーム'],['/admin/tasks','やること'],['/kansai/admin/panel','関西の日程'],['/kanto/admin/panel','関東の日程'],['/admin/lessons','変更・キャンセル'],['/admin/automations','自動通知'],['/admin/calendar','Googleカレンダー'],['/kanto/admin/carte','生徒カルテ'],['/kanto/admin/carte/notes','レッスン記録'],['/kanto/admin/carte/next','次回まとめ'],['/kanto/admin/carte/requests','リクエスト曲'],['/kanto/admin/carte/ranking','ランキング'],['/admin/attendance','出欠・月謝'],['/admin/songs','曲の管理'],['/admin/maintenance','状態・バックアップ']]; function go(){ var h=document.querySelector('header'); if(!h) return; if(document.getElementById('gnav')) return; var w=document.createElement('div'); w.id='gnav'; w.style.cssText='display:flex;gap:8px;align-items:center;margin-left:auto;flex-wrap:wrap'; if(!h.querySelector('a[href="/admin"]')){ var a=document.createElement('a'); a.href='/admin'; a.textContent='講師ホーム'; a.style.cssText='font-size:13px;white-space:nowrap'; w.appendChild(a); } var s=document.createElement('select'); s.setAttribute('aria-label','ページ移動'); s.style.cssText='height:34px;max-width:170px;border:1px solid var(--line,#bec5c9);border-radius:7px;padding:0 8px;font-size:13px;background:transparent;color:inherit'; var o='<option value="">ページ移動…</option>'; for(var i=0;i<L.length;i++){ o+='<option value="'+L[i][0]+'">'+L[i][1]+'</option>'; } s.innerHTML=o; s.onchange=function(){ if(s.value) location.href=s.value; }; w.appendChild(s); h.appendChild(w); h.style.display='flex'; h.style.alignItems='center'; h.style.flexWrap='wrap'; h.style.gap='10px'; } if(document.readyState==='loading'){ document.addEventListener('DOMContentLoaded',go); } else { go(); } })();</script></body></html>"""

CALENDAR_HTML = """<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Googleカレンダー</title><style>{{style}}</style></head><body><header><h1>Googleカレンダー</h1><a href="/admin">講師ホームに戻る</a></header><main>{% if notice %}<div class="notice">{{notice}}</div>{% endif %}<p class="muted">確定した日程を地域別カレンダーへ同期します。日程を確定・変更したときは自動同期され、ここから再同期もできます。</p><div class="grid" style="margin-top:16px">{% for item in statuses %}<section class="card"><span class="tag">{{item.label}}</span><h2>{{item.calendar_name}}</h2>{% if not item.configured %}<div class="error">連携設定がまだありません。</div>{% else %}<p>今後の確定 {{item.event_count}}件<br>同期済み {{item.synced_count}}件 ・ 未反映 {{item.pending_count}}件</p>{% if item.last_synced_at %}<p class="muted" style="margin-top:8px">最終同期: {{item.last_synced_at[:16].replace('T',' ')}}</p>{% endif %}{% if item.last_error %}<div class="error" style="margin-top:10px">前回エラー: {{item.last_error}}</div>{% endif %}<form method="post" action="/admin/calendar/{{item.tenant}}" style="margin-top:14px" onsubmit="return confirm('{{item.label}}の日程をGoogleカレンダーへ同期しますか？')"><button>{{item.label}}を今すぐ同期</button></form>{% endif %}</section>{% endfor %}</div><div class="warning" style="margin-top:16px">このアプリが作成した予定だけを更新・削除します。カレンダーに手入力した予定には触れません。</div></main><script>(function(){ var L=[['/admin','講師ホーム'],['/admin/tasks','やること'],['/kansai/admin/panel','関西の日程'],['/kanto/admin/panel','関東の日程'],['/admin/lessons','変更・キャンセル'],['/admin/automations','自動通知'],['/admin/calendar','Googleカレンダー'],['/kanto/admin/carte','生徒カルテ'],['/kanto/admin/carte/notes','レッスン記録'],['/kanto/admin/carte/next','次回まとめ'],['/kanto/admin/carte/requests','リクエスト曲'],['/kanto/admin/carte/ranking','ランキング'],['/admin/attendance','出欠・月謝'],['/admin/songs','曲の管理'],['/admin/maintenance','状態・バックアップ']]; function go(){ var h=document.querySelector('header'); if(!h) return; if(document.getElementById('gnav')) return; var w=document.createElement('div'); w.id='gnav'; w.style.cssText='display:flex;gap:8px;align-items:center;margin-left:auto;flex-wrap:wrap'; if(!h.querySelector('a[href="/admin"]')){ var a=document.createElement('a'); a.href='/admin'; a.textContent='講師ホーム'; a.style.cssText='font-size:13px;white-space:nowrap'; w.appendChild(a); } var s=document.createElement('select'); s.setAttribute('aria-label','ページ移動'); s.style.cssText='height:34px;max-width:170px;border:1px solid var(--line,#bec5c9);border-radius:7px;padding:0 8px;font-size:13px;background:transparent;color:inherit'; var o='<option value="">ページ移動…</option>'; for(var i=0;i<L.length;i++){ o+='<option value="'+L[i][0]+'">'+L[i][1]+'</option>'; } s.innerHTML=o; s.onchange=function(){ if(s.value) location.href=s.value; }; w.appendChild(s); h.appendChild(w); h.style.display='flex'; h.style.alignItems='center'; h.style.flexWrap='wrap'; h.style.gap='10px'; } if(document.readyState==='loading'){ document.addEventListener('DOMContentLoaded',go); } else { go(); } })();</script></body></html>"""

AUTOMATIONS_HTML = """<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>自動通知</title><style>{{style}}</style></head><body><header><h1>自動通知</h1><a href="/admin">講師ホームに戻る</a></header><main>{% if notice %}<div class="notice">{{notice}}</div>{% endif %}<p class="muted">起動維持の定期確認を利用して送信します。同じ対象・同じ回の通知は二重送信しません。</p><section class="card" style="margin-top:16px"><span class="tag">講師</span><h2>回答期限が過ぎたら自分に通知</h2><p class="muted">回答期限の翌日の指定時刻に、回答状況と未回答の人を自分のLINEに送ります（関西・関東・オンラインそれぞれ1回）。生徒には送りません。集計・確定はこれまでどおり手動です。</p><form method="post" action="/admin/automations/teacher"><label><input type="checkbox" name="enabled" value="1"{% if teacher.enabled %} checked{% endif %} style="width:auto;height:auto"> 自分に通知する</label><label>送信時刻（回答期限の翌日）</label><input type="time" name="time" value="{{teacher.time}}"><label>通知を受け取る人（自分のLINE）</label><select name="user_id"><option value="">自動（「野口亮」の名前の人）</option>{% for p in teacher_people %}<option value="{{p.user_id}}"{% if teacher.user_id==p.user_id %} selected{% endif %}>{{p.name}}（{{p.labels|join('・')}}）</option>{% endfor %}</select><p class="muted" style="margin-top:6px">{% if teacher_id %}今の送り先: {% for p in teacher_people if p.user_id==teacher_id %}{{p.name}}{% endfor %}{% else %}送り先が見つかりません。自分のLINEでBotを友だち追加してから選んでください。{% endif %}</p><div class="actions"><button>設定を保存</button></div></form></section><div class="grid" style="margin-top:16px">{% for item in statuses %}<section class="card"><span class="tag">{{item.label}}</span><h2>{{item.label}}の設定</h2><form method="post" action="/admin/automations/{{item.tenant}}"><label><input type="checkbox" name="unanswered_enabled" value="1"{% if item.settings.unanswered_enabled %} checked{% endif %} style="width:auto;height:auto"> 未回答者へ自動送信</label><label>送信時刻（回答期限の24時間前から）</label><input type="time" name="unanswered_time" value="{{item.settings.unanswered_time}}"><label><input type="checkbox" name="tomorrow_enabled" value="1"{% if item.settings.tomorrow_enabled %} checked{% endif %} style="width:auto;height:auto"> 前日確認を自動送信</label><label>送信時刻</label><input type="time" name="tomorrow_time" value="{{item.settings.tomorrow_time}}"><div class="actions"><button>設定を保存</button></div></form>{% if item.last_run %}<p class="muted" style="margin-top:14px">最終処理: {{(item.last_run.completed_at or item.last_run.started_at or '')[:16].replace('T',' ')}} / {{item.last_run.count or 0}}人{% if item.last_run.last_error %}<br>エラー: {{item.last_run.last_error}}{% endif %}</p>{% else %}<p class="muted" style="margin-top:14px">自動送信の履歴はまだありません。</p>{% endif %}</section>{% endfor %}</div></main><script>(function(){ var L=[['/admin','講師ホーム'],['/admin/tasks','やること'],['/kansai/admin/panel','関西の日程'],['/kanto/admin/panel','関東の日程'],['/admin/lessons','変更・キャンセル'],['/admin/automations','自動通知'],['/admin/calendar','Googleカレンダー'],['/kanto/admin/carte','生徒カルテ'],['/kanto/admin/carte/notes','レッスン記録'],['/kanto/admin/carte/next','次回まとめ'],['/kanto/admin/carte/requests','リクエスト曲'],['/kanto/admin/carte/ranking','ランキング'],['/admin/attendance','出欠・月謝'],['/admin/songs','曲の管理'],['/admin/maintenance','状態・バックアップ']]; function go(){ var h=document.querySelector('header'); if(!h) return; if(document.getElementById('gnav')) return; var w=document.createElement('div'); w.id='gnav'; w.style.cssText='display:flex;gap:8px;align-items:center;margin-left:auto;flex-wrap:wrap'; if(!h.querySelector('a[href="/admin"]')){ var a=document.createElement('a'); a.href='/admin'; a.textContent='講師ホーム'; a.style.cssText='font-size:13px;white-space:nowrap'; w.appendChild(a); } var s=document.createElement('select'); s.setAttribute('aria-label','ページ移動'); s.style.cssText='height:34px;max-width:170px;border:1px solid var(--line,#bec5c9);border-radius:7px;padding:0 8px;font-size:13px;background:transparent;color:inherit'; var o='<option value="">ページ移動…</option>'; for(var i=0;i<L.length;i++){ o+='<option value="'+L[i][0]+'">'+L[i][1]+'</option>'; } s.innerHTML=o; s.onchange=function(){ if(s.value) location.href=s.value; }; w.appendChild(s); h.appendChild(w); h.style.display='flex'; h.style.alignItems='center'; h.style.flexWrap='wrap'; h.style.gap='10px'; } if(document.readyState==='loading'){ document.addEventListener('DOMContentLoaded',go); } else { go(); } })();</script></body></html>"""

LESSONS_HTML = """<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>レッスン変更・キャンセル</title><style>{{style}}</style></head><body><header><h1>レッスン変更・キャンセル</h1><a href="/admin">講師ホームに戻る</a></header><main>{% if notice %}<div class="notice">{{notice}}</div>{% endif %}<p class="muted">変更後はGoogleカレンダーへ自動反映します。「生徒へLINE通知」を外すと、LINEを送らずに保存できます。</p>{% if lessons %}{% for item in lessons %}<section class="card" style="margin-top:14px"><span class="tag">{{item.label}}</span><h2>{{item.name or '名前未登録'}}</h2><form method="post" action="/admin/lessons/update"><input type="hidden" name="tenant" value="{{item.tenant}}"><input type="hidden" name="lesson_id" value="{{item.lesson_id}}"><div class="row"><div><label>日付</label><input type="date" name="day" value="{{item.date_value}}" required></div><div><label>教室</label><input name="location" value="{{item.location}}" maxlength="120"></div></div><div class="row"><div><label>開始</label><input type="time" name="time" value="{{item.time}}" required></div><div><label>終了</label><input type="time" name="end" value="{{item.end}}" required></div></div><label><input type="checkbox" name="notify" value="1" checked style="width:auto;height:auto"> 生徒へ変更内容をLINE通知</label><div class="actions"><button>変更を保存</button></div></form><form method="post" action="/admin/lessons/cancel" style="margin-top:10px" onsubmit="return confirm('このレッスンをキャンセルしますか？')"><input type="hidden" name="tenant" value="{{item.tenant}}"><input type="hidden" name="lesson_id" value="{{item.lesson_id}}"><label><input type="checkbox" name="notify" value="1" checked style="width:auto;height:auto"> 生徒へキャンセルをLINE通知</label><button class="danger">この回をキャンセル</button></form></section>{% endfor %}{% else %}<div class="card" style="margin-top:16px"><p class="muted">今後の確定レッスンはありません。</p></div>{% endif %}</main><script>(function(){ var L=[['/admin','講師ホーム'],['/admin/tasks','やること'],['/kansai/admin/panel','関西の日程'],['/kanto/admin/panel','関東の日程'],['/admin/lessons','変更・キャンセル'],['/admin/automations','自動通知'],['/admin/calendar','Googleカレンダー'],['/kanto/admin/carte','生徒カルテ'],['/kanto/admin/carte/notes','レッスン記録'],['/kanto/admin/carte/next','次回まとめ'],['/kanto/admin/carte/requests','リクエスト曲'],['/kanto/admin/carte/ranking','ランキング'],['/admin/attendance','出欠・月謝'],['/admin/songs','曲の管理'],['/admin/maintenance','状態・バックアップ']]; function go(){ var h=document.querySelector('header'); if(!h) return; if(document.getElementById('gnav')) return; var w=document.createElement('div'); w.id='gnav'; w.style.cssText='display:flex;gap:8px;align-items:center;margin-left:auto;flex-wrap:wrap'; if(!h.querySelector('a[href="/admin"]')){ var a=document.createElement('a'); a.href='/admin'; a.textContent='講師ホーム'; a.style.cssText='font-size:13px;white-space:nowrap'; w.appendChild(a); } var s=document.createElement('select'); s.setAttribute('aria-label','ページ移動'); s.style.cssText='height:34px;max-width:170px;border:1px solid var(--line,#bec5c9);border-radius:7px;padding:0 8px;font-size:13px;background:transparent;color:inherit'; var o='<option value="">ページ移動…</option>'; for(var i=0;i<L.length;i++){ o+='<option value="'+L[i][0]+'">'+L[i][1]+'</option>'; } s.innerHTML=o; s.onchange=function(){ if(s.value) location.href=s.value; }; w.appendChild(s); h.appendChild(w); h.style.display='flex'; h.style.alignItems='center'; h.style.flexWrap='wrap'; h.style.gap='10px'; } if(document.readyState==='loading'){ document.addEventListener('DOMContentLoaded',go); } else { go(); } })();</script></body></html>"""

ATTENDANCE_HTML = """<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>出欠・月謝</title><style>{{style}}</style></head><body><header><h1>出欠・月謝</h1><a href="/admin">講師ホームに戻る</a></header><main>{% if notice %}<div class="notice">{{notice}}</div>{% endif %}<form method="get" action="/admin/attendance" class="form"><label>表示する月</label><div class="row"><input type="month" name="month" value="{{data.month}}"><button>この月を表示</button></div></form><h2 class="section-title">月間まとめ</h2><div class="grid">{% for student in data.students %}<section class="card"><h2>{{student.display_name}}</h2><p>出席 {{student.counts.attended}}回 / 予定 {{student.counts.scheduled}}回 / 欠席 {{student.counts.absent}}回 / キャンセル {{student.counts.cancelled}}回</p><form method="post" action="/admin/attendance/tuition"><input type="hidden" name="month" value="{{data.month}}"><input type="hidden" name="user_id" value="{{student.user_id}}"><label>月謝</label><input type="number" name="amount" min="0" value="{{student.amount}}"><label><input type="checkbox" name="paid" value="1"{% if student.paid %} checked{% endif %} style="width:auto;height:auto"> 入金済み</label><label>月謝メモ</label><input name="note" value="{{student.note}}" maxlength="500"><div class="actions"><button>月謝を保存</button></div></form></section>{% endfor %}</div><h2 class="section-title">レッスンごとの出欠</h2>{% if data.rows %}<table class="small-table"><tr><th>日時</th><th>地域・生徒</th><th>出欠・メモ</th></tr>{% for row in data.rows %}<tr><td>{{row.date_value}}<br>{{row.time}}〜{{row.end}}</td><td><span class="tag">{{row.label}}</span><br><b>{{row.display_name}}</b>{% if row.location %}<br><span class="muted">{{row.location}}</span>{% endif %}</td><td><form method="post" action="/admin/attendance/record"><input type="hidden" name="month" value="{{data.month}}"><input type="hidden" name="record_id" value="{{row.id}}"><select name="status">{% for key,label in data.statuses.items() %}<option value="{{key}}"{% if row.status==key %} selected{% endif %}>{{label}}</option>{% endfor %}</select><input name="note" value="{{row.note}}" maxlength="500" placeholder="メモ（任意）" style="margin-top:6px"><button style="margin-top:6px">保存</button></form></td></tr>{% endfor %}</table>{% else %}<div class="card"><p class="muted">この月のレッスン記録はありません。</p></div>{% endif %}</main><script>(function(){ var L=[['/admin','講師ホーム'],['/admin/tasks','やること'],['/kansai/admin/panel','関西の日程'],['/kanto/admin/panel','関東の日程'],['/admin/lessons','変更・キャンセル'],['/admin/automations','自動通知'],['/admin/calendar','Googleカレンダー'],['/kanto/admin/carte','生徒カルテ'],['/kanto/admin/carte/notes','レッスン記録'],['/kanto/admin/carte/next','次回まとめ'],['/kanto/admin/carte/requests','リクエスト曲'],['/kanto/admin/carte/ranking','ランキング'],['/admin/attendance','出欠・月謝'],['/admin/songs','曲の管理'],['/admin/maintenance','状態・バックアップ']]; function go(){ var h=document.querySelector('header'); if(!h) return; if(document.getElementById('gnav')) return; var w=document.createElement('div'); w.id='gnav'; w.style.cssText='display:flex;gap:8px;align-items:center;margin-left:auto;flex-wrap:wrap'; if(!h.querySelector('a[href="/admin"]')){ var a=document.createElement('a'); a.href='/admin'; a.textContent='講師ホーム'; a.style.cssText='font-size:13px;white-space:nowrap'; w.appendChild(a); } var s=document.createElement('select'); s.setAttribute('aria-label','ページ移動'); s.style.cssText='height:34px;max-width:170px;border:1px solid var(--line,#bec5c9);border-radius:7px;padding:0 8px;font-size:13px;background:transparent;color:inherit'; var o='<option value="">ページ移動…</option>'; for(var i=0;i<L.length;i++){ o+='<option value="'+L[i][0]+'">'+L[i][1]+'</option>'; } s.innerHTML=o; s.onchange=function(){ if(s.value) location.href=s.value; }; w.appendChild(s); h.appendChild(w); h.style.display='flex'; h.style.alignItems='center'; h.style.flexWrap='wrap'; h.style.gap='10px'; } if(document.readyState==='loading'){ document.addEventListener('DOMContentLoaded',go); } else { go(); } })();</script></body></html>"""


# 曲名から推測したアーティスト候補。講師がタスクページで確認し、選んだものだけ登録する。
ARTIST_SUGGESTIONS = {
    427: "はっぴいえんど",
    426: "坂本九",
    424: "花は咲くプロジェクト",
    417: "井上あずみ",
    416: "坂本龍一",
    414: "B.J. Thomas",
    413: "Carole King",
    412: "Eagles",
    410: "スピッツ",
    409: "KAN",
    408: "あいみょん",
    407: "STING / The Police",
    406: "STING / The Police",
    405: "Elvis Presley",
    404: "坂本九",
    403: "Bette Midler",
    402: "Eric Clapton",
    400: "竹内まりや",
    394: "一青窈",
    389: "松任谷由実 / 荒井由実",
    373: "浦島太郎（桐谷健太）",
    371: "John Lennon",
    364: "ジャズスタンダード",
    363: "ジャズスタンダード",
    355: "The Beatles",
    353: "ジャズスタンダード",
    352: "Billy Joel",
    349: "土居康宏",
    348: "BTS",
    347: "BTS",
    346: "絢香",
    344: "Carpenters",
    342: "Vaundy",
    431: "讃美歌",
    425: "ハワイアン伝統曲",
    422: "Burt Bacharach",
    395: "ハワイアン伝統曲",
    361: "讃美歌",
    358: "ジャズスタンダード",
    357: "讃美歌",
    341: "あいみょん",
    340: "あいみょん",
    339: "桑田佳祐",
    338: "小田和正",
    337: "尾崎豊",
    336: "Burt Bacharach",
    335: "竹内まりや",
    334: "あいみょん",
    332: "斉藤由貴",
    331: "B.J. Thomas",
    330: "Skoop on Somebody",
    329: "Bruno Mars",
    327: "久石譲",
    326: "AI",
    325: "back number",
    324: "Official髱男dism",
    323: "Official髱男dism",
    322: "Mr.Children",
    321: "aiko",
    320: "Skoop on Somebody",
    318: "King Gnu",
    317: "サザンオールスターズ",
    316: "スピッツ",
    315: "ジャズスタンダード",
    314: "The Beatles",
    312: "スピッツ",
    311: "スピッツ",
    310: "The Beatles",
    1: "SMAP",
    2: "Mr.Children",
    3: "BEGIN",
    10: "一青窈",
    12: "John Lennon",
    13: "井上あずみ",
    14: "竹内まりや",
    15: "井上あずみ",
    16: "SMAP",
    19: "夏川りみ",
    20: "DREAMS COME TRUE",
    21: "坂本九",
    22: "aiko",
    25: "Eagles",
    27: "久保田利伸",
    38: "DREAMS COME TRUE",
    39: "杏里",
    41: "クリスマス伝統曲",
    44: "Boz Scaggs",
    47: "斉藤和義",
    52: "チューリップ",
    53: "SUPER BUTTER DOG",
    55: "THE BOOM",
    57: "夏川りみ",
    61: "秦基博",
    62: "山下達郎",
    63: "桑田佳祐",
    65: "佐野元春",
    68: "坂本九",
    69: "喜納昌吉",
    70: "BEGIN",
    71: "坂本九",
    72: "ザ・タイマーズ",
    75: "花＊花",
    76: "Eric Clapton",
    79: "花＊花",
    80: "サザンオールスターズ",
    82: "松任谷由実 / 荒井由実",
    83: "aiko",
    84: "Elvis Presley",
    86: "ゴンチチ",
    87: "桑田佳祐",
    88: "堺正章",
    89: "B'z",
    90: "秦基博",
    91: "ハワイアン伝統曲",
    92: "Edith Piaf",
    93: "ハワイアン伝統曲",
    94: "ハワイアン伝統曲",
    95: "AI",
    96: "AI",
    97: "浦島太郎（桐谷健太）",
    99: "松任谷由実 / 荒井由実",
    100: "浦島太郎（桐谷健太）",
    102: "竹内まりや",
    103: "Eagles",
    104: "風",
    106: "加藤和彦 / 北山修",
    107: "かぐや姫",
    110: "スピッツ",
    111: "井上陽水",
    112: "スピッツ",
    113: "井上陽水",
    114: "井上陽水 / 安全地帯",
    116: "ハワイアン伝統曲",
    117: "The Beatles",
    118: "山口百恵",
    119: "松田聖子",
    120: "松田聖子",
    121: "山崎まさよし",
    122: "山崎まさよし",
    123: "杏里",
    124: "宇多田ヒカル",
    125: "宇多田ヒカル",
    126: "美空ひばり",
    128: "Scott Joplin",
    130: "Stevie Wonder",
    132: "スピッツ",
    133: "星野源",
    134: "星野源",
    135: "Peter, Paul and Mary",
    136: "松任谷由実 / 荒井由実",
    141: "KAN",
    142: "BEGIN",
    143: "桑田佳祐",
    144: "サザンオールスターズ",
    145: "財津和夫",
    146: "宇多田ヒカル",
    152: "久保田利伸",
    153: "宇多田ヒカル",
    154: "Eric Clapton",
    155: "山崎まさよし",
    156: "山崎まさよし",
    157: "ASKA",
    158: "スキマスイッチ",
    160: "久保田利伸",
    161: "TUBE",
    162: "Louis Armstrong",
    163: "井上陽水 / 安全地帯",
    164: "米津玄師",
    165: "桑田佳祐",
    166: "米津玄師",
    167: "米津玄師",
    168: "米津玄師",
    171: "サザンオールスターズ",
    172: "DAOKO × 米津玄師",
    173: "チューリップ",
    174: "DAOKO × 米津玄師",
    175: "MISIA",
    177: "尾崎豊",
    179: "竹内まりや",
    180: "Michael Jackson",
    181: "ZARD",
    183: "BEGIN",
    184: "サザンオールスターズ",
    185: "玉置浩二",
    187: "サザンオールスターズ",
    188: "あいみょん",
    190: "ディズニー",
    191: "あいみょん",
    194: "ザ・タイマーズ",
    195: "ザ・タイマーズ",
    197: "ザ・タイマーズ",
    198: "Superfly",
    199: "花＊花",
    200: "星野源",
    203: "星野源",
    204: "あいみょん",
    205: "新沢としひこ",
    206: "竹内まりや",
    207: "Official髭男dism",
    208: "新沢としひこ",
    211: "夏川りみ",
    213: "ゴンチチ",
    215: "Official髭男dism",
    216: "一青窈",
    217: "JUJU",
    218: "ディズニー",
    219: "Mr.Children",
    220: "サザンオールスターズ",
    221: "井上陽水 / 安全地帯",
    222: "Superfly",
    224: "あいみょん",
    225: "ジャズスタンダード",
    226: "サザンオールスターズ",
    227: "Mr.Children",
    229: "瑛人",
    230: "瑛人",
    231: "ジャズスタンダード",
    233: "瑛人",
    234: "Elvis Presley",
    235: "福山雅治",
    238: "スキマスイッチ",
    239: "中島美嘉",
    241: "DISH//",
    242: "秦基博",
    244: "松田聖子",
    245: "今井美樹",
    249: "Eagles",
    250: "あいみょん",
    251: "LiSA",
    252: "小田和正",
    255: "あいみょん",
    258: "菅田将暉",
    260: "あいみょん",
    261: "瑛人",
    262: "Mr.Children",
    265: "藤井風",
    269: "緑黄色社会",
    271: "大滝詠一",
    272: "サザンオールスターズ",
    273: "宇多田ヒカル",
    274: "宇多田ヒカル",
    275: "藤井風",
    276: "フジファブリック",
    278: "プリンセス プリンセス",
    280: "椎名林檎",
    281: "コブクロ",
    282: "ディズニー",
    285: "藤井風",
    286: "西野カナ",
    289: "福山雅治",
    294: "中西保志",
    298: "ウルフルズ",
    299: "忌野清志郎",
    300: "ウルフルズ",
    302: "安全地帯",
    303: "ジャズスタンダード",
    304: "KinKi Kids",
    305: "KinKi Kids",
    306: "Official髭男dism",
    307: "優里",
    308: "チューリップ",
    309: "チューリップ",
    360: "Burt Bacharach",
}

# すでに入っているアーティスト名のうち、誤記・表記ゆれを直す候補。
ARTIST_FIXES = {
    430: "ケイスケサカモト",
    399: "井上陽水",
    386: "Carpenters",
    384: "Eagles",
    43: "松任谷由実 / 荒井由実",
}


TASKS_HTML = """<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>タスク</title><style>{{style}}.tag{display:inline-block;margin-left:8px;padding:2px 8px;border-radius:10px;background:#eef2f4;color:#4a5560;font-size:12px}.small-table{width:100%;border-collapse:collapse;font-size:13px}.small-table th,.small-table td{border-bottom:1px solid #e3e7ea;padding:6px 8px;text-align:left}.small-table th{color:#687078;font-weight:600}details{border:1px solid #e3e7ea;border-radius:10px;padding:10px 14px;margin-top:12px;background:#fff}summary{cursor:pointer;font-weight:700;font-size:15px}details[open]>summary{margin-bottom:10px}.blocked{color:#b4232a;font-size:12px}</style></head><body><header><h1>タスク</h1><a class="button sub" href="/admin">講師ホームへ</a></header><main><section class="hero"><div><h2>未入力・未対応のまとめ</h2><p>公開中の曲 {{total}}曲が対象です。終わった項目は見出しを押すと畳めます。</p></div></section>{% if notice %}<p class="muted" style="padding:8px 12px;border:1px solid #e3e7ea;border-radius:8px">{{notice}}</p>{% endif %}<details open><summary>未対応のリクエスト（{{dashboard.carte.open_requests}}件）</summary><p class="muted">生徒から届いた曲のリクエストです。</p><p><a class="button sub" href="/kanto/admin/carte/requests">リクエスト一覧を開く</a></p></details>{% if fixes %}<details open><summary>アーティスト名の修正（{{fixes|length}}件）</summary><p class="muted">誤記や表記ゆれです。<b>上書きされます。</b></p><form method="post" action="/admin/tasks/artists"><input type="hidden" name="force" value="1"><table class="small-table"><tr><th></th><th>ID</th><th>曲名</th><th>現在</th><th>修正後</th></tr>{% for m in fixes %}<tr><td><input type="checkbox" name="ids" value="{{m.id}}" checked></td><td>{{m.id}}</td><td>{{m.title}}</td><td>{{m.artist}}</td><td><b>{{repairs[m.id]}}</b></td></tr>{% endfor %}</table><p><button class="button" type="submit">チェックした曲を修正する</button></p></form></details>{% endif %}{% if picks %}<details open><summary>アーティスト名の候補（{{picks|length}}曲）</summary><p class="muted">曲名から推測した候補です。<b>合っているものだけチェック</b>してください。18秒で区切るので、残ったらもう一度押してください。</p><form method="post" action="/admin/tasks/artists"><table class="small-table"><tr><th></th><th>ID</th><th>曲名</th><th>候補</th></tr>{% for m in picks %}<tr><td>{% if m.id in blocked %}<input type="checkbox" disabled>{% else %}<input type="checkbox" name="ids" value="{{m.id}}" checked>{% endif %}</td><td>{{m.id}}</td><td>{{m.title}}{% if m.id in blocked %}<br><span class="blocked">曲名が重複しているため登録できません</span>{% endif %}</td><td>{{suggestions[m.id]}}</td></tr>{% endfor %}</table><p><button class="button" type="submit">チェックした曲を登録する</button></p></form></details>{% endif %}{% if groups_c %}<details open><summary>同じ曲のまとめ（未確認 {{groups_new|length}}組）</summary><p class="muted">Key違い・simple版などを1曲としてまとめる候補です。<b>同じ曲のものだけチェック</b>してください。</p><form method="post" action="/admin/tasks/groups">{% if groups_new %}<table class="small-table"><tr><th></th><th>まとめ名</th><th>曲</th></tr>{% for g in groups_new %}<tr><td><input type="checkbox" name="keys" value="{{g.key}}"></td><td><b>{{g.title}}</b><br><span class="muted">{{g.rows|length}}曲{% if g.variant %} / 要確認{% endif %}</span></td><td>{% for m in g.rows %}<div>{{m.id}} {{m.title}}</div>{% endfor %}</td></tr>{% endfor %}</table>{% else %}<p class="muted">未確認の候補はありません。</p>{% endif %}{% if groups_done %}<details><summary>まとめ済み {{groups_done|length}}組（チェックを外すと解除されます）</summary><table class="small-table"><tr><th></th><th>まとめ名</th><th>曲</th></tr>{% for g in groups_done %}<tr><td><input type="checkbox" name="keys" value="{{g.key}}" checked></td><td><b>{{g.title}}</b><br><span class="muted">{{g.rows|length}}曲</span></td><td>{% for m in g.rows %}<div>{{m.id}} {{m.title}}</div>{% endfor %}</td></tr>{% endfor %}</table></details>{% endif %}<p><button class="button" type="submit">この内容で保存する</button></p></form></details>{% endif %}{% for g in groups %}<details><summary>{{g.title}}（{{g.rows|length}}曲）</summary><p class="muted">{{g.note}}</p>{% if g.rows %}<table class="small-table"><tr><th>ID</th><th>曲名</th><th>楽器</th><th></th></tr>{% for m in g.rows[:300] %}<tr><td>{{m.id}}</td><td>{{m.title}}</td><td>{{m.instrument}}</td><td><a href="/admin/songs?edit_id={{m.id}}">編集</a></td></tr>{% endfor %}</table>{% if g.rows|length > 300 %}<p class="muted">ほか {{g.rows|length - 300}}曲</p>{% endif %}{% else %}<p class="muted">ありません。</p>{% endif %}</details>{% endfor %}</main><script>(function(){ var L=[['/admin','講師ホーム'],['/admin/tasks','やること'],['/kansai/admin/panel','関西の日程'],['/kanto/admin/panel','関東の日程'],['/admin/lessons','変更・キャンセル'],['/admin/automations','自動通知'],['/admin/calendar','Googleカレンダー'],['/kanto/admin/carte','生徒カルテ'],['/kanto/admin/carte/notes','レッスン記録'],['/kanto/admin/carte/next','次回まとめ'],['/kanto/admin/carte/requests','リクエスト曲'],['/kanto/admin/carte/ranking','ランキング'],['/admin/attendance','出欠・月謝'],['/admin/songs','曲の管理'],['/admin/maintenance','状態・バックアップ']]; function go(){ var h=document.querySelector('header'); if(!h) return; if(document.getElementById('gnav')) return; var w=document.createElement('div'); w.id='gnav'; w.style.cssText='display:flex;gap:8px;align-items:center;margin-left:auto;flex-wrap:wrap'; if(!h.querySelector('a[href="/admin"]')){ var a=document.createElement('a'); a.href='/admin'; a.textContent='講師ホーム'; a.style.cssText='font-size:13px;white-space:nowrap'; w.appendChild(a); } var s=document.createElement('select'); s.setAttribute('aria-label','ページ移動'); s.style.cssText='height:34px;max-width:170px;border:1px solid var(--line,#bec5c9);border-radius:7px;padding:0 8px;font-size:13px;background:transparent;color:inherit'; var o='<option value="">ページ移動…</option>'; for(var i=0;i<L.length;i++){ o+='<option value="'+L[i][0]+'">'+L[i][1]+'</option>'; } s.innerHTML=o; s.onchange=function(){ if(s.value) location.href=s.value; }; w.appendChild(s); h.appendChild(w); h.style.display='flex'; h.style.alignItems='center'; h.style.flexWrap='wrap'; h.style.gap='10px'; } if(document.readyState==='loading'){ document.addEventListener('DOMContentLoaded',go); } else { go(); } })();</script></body></html>"""


def _song_base(title: str) -> str:
    """曲名から比較用のキーを作る。全角スペースと連続スペースをそろえる。"""
    text = str(title or "").replace("\u3000", " ").strip()
    return " ".join(text.split()).lower()


def song_group_candidates(items):
    """同じ曲とみられる組み合わせを拾う。自動では統合せず候補として返す。"""
    by_base = {}
    for item in items:
        by_base.setdefault(_song_base(item.get("title", "")), []).append(item)

    bases = sorted([b for b in by_base if b], key=lambda b: (len(b), b))
    taken = set()
    groups = []
    for base in bases:
        if base in taken:
            continue
        members = list(by_base[base])
        has_variant = False
        for other in bases:
            if other == base or other in taken:
                continue
            if other.startswith(base) and other[len(base) : len(base) + 1] == " ":
                members.extend(by_base[other])
                taken.add(other)
                has_variant = True
        if len(members) < 2:
            continue
        taken.add(base)
        members.sort(key=lambda m: m.get("id", 0))
        groups.append(
            {
                "key": base,
                "title": by_base[base][0].get("title", ""),
                "rows": members,
                "variant": has_variant,
            }
        )
    groups.sort(key=lambda g: (0 if g["variant"] else 1, -len(g["rows"]), g["key"]))
    return groups

def create_admin_portal_blueprint():
    bp = Blueprint("teacher_admin", __name__)

    def require_teacher():
        if not teacher_session_ok():
            abort(403)

    def teacher_only(func):
        @wraps(func)
        def wrapped(*args, **kwargs):
            require_teacher()
            return func(*args, **kwargs)

        return wrapped

    @bp.get("/admin")
    def home():
        if not teacher_session_ok():
            return redirect("/admin/login")
        from lesson_operations import dashboard_data

        return render_template_string(
            HOME_HTML, style=BASE_STYLE, dashboard=dashboard_data()
        )

    @bp.route("/admin/login", methods=["GET", "POST"])
    def login():
        if teacher_session_ok():
            return redirect("/admin")
        error = ""
        if request.method == "POST":
            key = request.remote_addr or "unknown"
            now = time.time()
            _failed_logins[key] = [at for at in _failed_logins[key] if now - at < 600]
            if len(_failed_logins[key]) >= 5:
                error = "試行回数が多いため、10分ほど待ってからお試しください。"
            elif password_ok(request.form.get("password", "")):
                _failed_logins.pop(key, None)
                return set_teacher_cookie(make_response(redirect("/admin")))
            else:
                _failed_logins[key].append(now)
                error = "合言葉が違います。"
        return render_template_string(LOGIN_HTML, style=BASE_STYLE, error=error), (401 if error else 200)

    @bp.post("/admin/logout")
    def logout():
        response = make_response(redirect("/admin/login"))
        return clear_teacher_cookie(response)

    @bp.route("/admin/songs", methods=["GET", "POST"])
    @teacher_only
    def songs():
        from carte import (
            add_material,
            get_request,
            load_materials,
            mark_request_added,
            update_material,
        )

        values = dict(request.form) if request.method == "POST" else {}
        error = ""
        notice = request.args.get("notice", "")
        request_item = None
        if request.method == "POST":
            material_id = str(values.get("material_id", "")).strip()
            if material_id.isdigit():
                item, error = update_material(int(material_id), values, "update")
                source = item.get("source", "") if item else ""
            else:
                item, source, error = add_material(values)
            if not error:
                request_id = str(values.get("request_id", "")).strip()
                if request_id:
                    mark_request_added(request_id, item["id"])
                label = "変更を保存" if material_id else (
                    "Google Sheetとカルテに追加" if source == "sheet" else "共通カルテに追加"
                )
                return _notice_redirect(
                    "/admin/songs", f"ID {item['id']}：{label}しました"
                )
        else:
            edit_id = str(request.args.get("edit_id", "")).strip()
            request_id = str(request.args.get("request_id", "")).strip()
            try:
                materials = load_materials(force=True, include_inactive=True)
            except TypeError:  # keeps simple test doubles and older adapters compatible
                materials = load_materials(force=True)
            if edit_id.isdigit():
                item = next((row for row in materials if row.get("id") == int(edit_id)), None)
                if item:
                    values = {key: item.get(key, "") for key in (
                        "title", "instrument", "kind", "artist", "video", "note", "genre"
                    )}
                    values["material_id"] = str(item["id"])
                else:
                    error = "編集する曲が見つかりません。"
            elif request_id:
                request_item = get_request(request_id)
                if request_item:
                    values = {
                        "title": request_item.get("title", ""),
                        "artist": request_item.get("artist", ""),
                        "instrument": request_item.get("instrument", ""),
                        "note": request_item.get("comment", ""),
                        "request_id": request_id,
                    }
                else:
                    error = "リクエストが見つかりません。"
        try:
            materials = load_materials(
                force=bool(request.method == "POST"), include_inactive=True
            )
        except TypeError:  # keeps simple test doubles and older adapters compatible
            materials = load_materials(force=bool(request.method == "POST"))
        materials = [
            {
                "id": row.get("id", ""),
                "title": row.get("title", ""),
                "artist": row.get("artist", ""),
                "instrument": row.get("instrument", ""),
                "kind": row.get("kind", ""),
                "genre": row.get("genre", ""),
                "active": row.get("active", True),
                **row,
            }
            for row in materials
            if isinstance(row, dict)
        ]
        return render_template_string(
            SONGS_HTML,
            style=BASE_STYLE,
            values=values,
            error=error,
            notice=notice,
            materials=materials,
            request_item=request_item,
            sheet_writer=bool(os.environ.get("REPERTOIRE_SHEET_WRITE_URL", "").strip()),
        ), (400 if error else 200)

    @bp.post("/admin/songs/visibility")
    @teacher_only
    def song_visibility():
        from carte import update_material

        try:
            material_id = int(request.form.get("material_id", ""))
        except (TypeError, ValueError):
            abort(400)
        action = str(request.form.get("action", ""))
        item, error = update_material(material_id, action=action)
        if error:
            return _notice_redirect("/admin/songs", error)
        verb = "非公開にしました" if action == "archive" else "再公開しました"
        return _notice_redirect("/admin/songs", f"ID {item['id']}：{verb}")

    @bp.get("/admin/maintenance")
    @teacher_only
    def maintenance_page():
        from maintenance import list_snapshots, system_status

        return render_template_string(
            MAINTENANCE_HTML,
            style=BASE_STYLE,
            status=system_status(),
            snapshots=list_snapshots(),
            notice=request.args.get("notice", ""),
        )

    @bp.post("/admin/maintenance/backup")
    @teacher_only
    def create_backup():
        from maintenance import save_snapshot

        snapshot = save_snapshot()
        return _notice_redirect(
            "/admin/maintenance",
            snapshot["created_at"] + ":バックアップを保存しました",
        )

    @bp.get("/admin/maintenance/backup.json")
    @teacher_only
    def download_backup():
        from maintenance import build_snapshot

        payload = json.dumps(build_snapshot(), ensure_ascii=False, indent=2)
        response = make_response(payload)
        response.mimetype = "application/json"
        response.headers["Content-Disposition"] = "attachment; filename=lesson-backup.json"
        response.headers["Cache-Control"] = "no-store"
        return response

    @bp.route("/admin/maintenance/restore/<int:index>", methods=["GET", "POST"])
    @teacher_only
    def restore_backup(index):
        from maintenance import list_snapshots, restore_snapshot

        snapshot = next((row for row in list_snapshots() if row["index"] == index), None)
        if not snapshot:
            abort(404)
        if request.method == "POST":
            try:
                result = restore_snapshot(index)
            except ValueError as exc:
                return _notice_redirect("/admin/maintenance", str(exc))
            return _notice_redirect(
                "/admin/maintenance",
                f"{result['restored_at']} の状態へ復元しました。復元直前の状態も保存済みです。",
            )
        return render_template_string(
            RESTORE_HTML, style=BASE_STYLE, snapshot=snapshot
        )

    @bp.get("/admin/reminders/<tenant>")
    @teacher_only
    def reminders(tenant):
        from lesson_operations import TENANT_LABELS, reminder_preview

        if tenant not in TENANT_LABELS:
            abort(404)
        return render_template_string(
            REMINDERS_HTML,
            style=BASE_STYLE,
            tenant=tenant,
            label=TENANT_LABELS[tenant],
            previews=[
                reminder_preview(tenant, "unanswered"),
                reminder_preview(tenant, "tomorrow"),
            ],
            notice=request.args.get("notice", ""),
        )

    @bp.get("/admin/calendar")
    @teacher_only
    def calendar_page():
        from lesson_operations import TENANT_LABELS, calendar_sync_status

        return render_template_string(
            CALENDAR_HTML,
            style=BASE_STYLE,
            statuses=[calendar_sync_status(name) for name in TENANT_LABELS],
            notice=request.args.get("notice", ""),
        )

    @bp.post("/admin/calendar/<tenant>")
    @teacher_only
    def calendar_sync(tenant):
        from lesson_operations import TENANT_LABELS, sync_calendar_schedule

        if tenant not in TENANT_LABELS:
            abort(404)
        result = sync_calendar_schedule(tenant)
        if result["ok"]:
            message = (
                f"{TENANT_LABELS[tenant]}を同期しました。"
                f"追加 {result['created']}件・更新 {result['updated']}件・削除 {result['deleted']}件"
            )
        else:
            message = f"{TENANT_LABELS[tenant]}の同期に失敗しました: {result['error']}"
        return _notice_redirect("/admin/calendar", message)

    @bp.post("/admin/reminders/<tenant>/<kind>")
    @teacher_only
    def send_reminder(tenant, kind):
        from app import push_text_message
        from lesson_operations import TENANT_LABELS, send_reminders

        if tenant not in TENANT_LABELS or kind not in {"unanswered", "tomorrow"}:
            abort(404)
        result = send_reminders(tenant, kind, push_text_message)
        if not result["ok"]:
            message = f"{result['count']}人まで送信しました。{result['error']} 再送前にLINE履歴を確認してください。"
        else:
            message = f"{result['label']}を{result['count']}人へ送信しました。"
        return _notice_redirect(
            f"/admin/reminders/{tenant}",
            message,
        )

    @bp.get("/admin/automations")
    @teacher_only
    def automations_page():
        from lesson_operations import TENANT_NAMES, automation_status

        from lesson_operations import teacher_candidates, teacher_notify_settings, teacher_user_id

        return render_template_string(
            AUTOMATIONS_HTML,
            style=BASE_STYLE,
            statuses=[automation_status(name) for name in TENANT_NAMES],
            teacher=teacher_notify_settings(),
            teacher_id=teacher_user_id(),
            teacher_people=teacher_candidates(),
            notice=request.args.get("notice", ""),
        )

    @bp.post("/admin/automations/teacher")
    @teacher_only
    def automations_teacher_save():
        from lesson_operations import save_teacher_notify

        try:
            save_teacher_notify(request.form)
            message = "講師への通知設定を保存しました。"
        except ValueError as exc:
            message = str(exc)
        return _notice_redirect("/admin/automations", message)

    @bp.post("/admin/automations/<tenant>")
    @teacher_only
    def automations_save(tenant):
        from lesson_operations import TENANT_LABELS, save_automation_settings

        if tenant not in TENANT_LABELS:
            abort(404)
        try:
            save_automation_settings(tenant, request.form)
            message = f"{TENANT_LABELS[tenant]}の自動通知設定を保存しました。"
        except ValueError as exc:
            message = str(exc)
        return _notice_redirect("/admin/automations", message)

    @bp.get("/admin/lessons")
    @teacher_only
    def lessons_page():
        from lesson_operations import lessons_data

        return render_template_string(
            LESSONS_HTML,
            style=BASE_STYLE,
            lessons=lessons_data(),
            notice=request.args.get("notice", ""),
        )

    @bp.post("/admin/lessons/update")
    @teacher_only
    def lesson_update():
        from app import push_text_message
        from lesson_operations import TENANT_LABELS, update_lesson

        tenant = str(request.form.get("tenant") or "")
        if tenant not in TENANT_LABELS:
            abort(404)
        try:
            result = update_lesson(
                tenant,
                str(request.form.get("lesson_id") or ""),
                request.form,
                push_text=push_text_message,
                notify=bool(request.form.get("notify")),
            )
            message = f"{TENANT_LABELS[tenant]}のレッスンを変更しました。"
            if request.form.get("notify"):
                message += f" LINEは{result['sent']}人へ送信しました。"
            if result.get("error"):
                message += f" LINE送信エラー: {result['error']}"
            if result["calendar"].get("configured") and not result["calendar"].get("ok"):
                message += " Googleカレンダーは未反映です。"
        except ValueError as exc:
            message = f"保存できませんでした: {exc}"
        return _notice_redirect("/admin/lessons", message)

    @bp.post("/admin/lessons/cancel")
    @teacher_only
    def lesson_cancel():
        from app import push_text_message
        from lesson_operations import TENANT_LABELS, cancel_lesson

        tenant = str(request.form.get("tenant") or "")
        if tenant not in TENANT_LABELS:
            abort(404)
        try:
            result = cancel_lesson(
                tenant,
                str(request.form.get("lesson_id") or ""),
                push_text=push_text_message,
                notify=bool(request.form.get("notify")),
            )
            message = f"{TENANT_LABELS[tenant]}のレッスンをキャンセルしました。"
            if request.form.get("notify"):
                message += f" LINEは{result['sent']}人へ送信しました。"
            if result.get("error"):
                message += f" LINE送信エラー: {result['error']}"
            if result["calendar"].get("configured") and not result["calendar"].get("ok"):
                message += " Googleカレンダーは未反映です。"
        except ValueError as exc:
            message = f"キャンセルできませんでした: {exc}"
        return _notice_redirect("/admin/lessons", message)

    @bp.get("/admin/attendance")
    @teacher_only
    def attendance_page():
        from lesson_operations import attendance_month_data

        return render_template_string(
            ATTENDANCE_HTML,
            style=BASE_STYLE,
            data=attendance_month_data(request.args.get("month", "")),
            notice=request.args.get("notice", ""),
        )

    @bp.post("/admin/attendance/record")
    @teacher_only
    def attendance_record():
        from lesson_operations import update_attendance_record

        month = str(request.form.get("month") or "")
        try:
            update_attendance_record(
                str(request.form.get("record_id") or ""),
                str(request.form.get("status") or ""),
                str(request.form.get("note") or ""),
            )
            message = "出欠を保存しました。"
        except ValueError as exc:
            message = str(exc)
        return _notice_redirect(f"/admin/attendance?month={month}", message)

    @bp.post("/admin/attendance/tuition")
    @teacher_only
    def attendance_tuition():
        from lesson_operations import save_tuition_record

        month = str(request.form.get("month") or "")
        try:
            save_tuition_record(
                str(request.form.get("user_id") or ""),
                month,
                request.form.get("amount", "0"),
                bool(request.form.get("paid")),
                str(request.form.get("note") or ""),
            )
            message = "月謝を保存しました。"
        except ValueError as exc:
            message = str(exc)
        return _notice_redirect(f"/admin/attendance?month={month}", message)

    @bp.post("/admin/maintenance/keepalive")
    @teacher_only
    def keepalive_action():
        import keepalive

        action = request.form.get("action", "")
        if action == "on":
            message = keepalive.arm("") or "cron-job.orgが設定されていません。"
        elif action == "off":
            message = keepalive.disarm() or "cron-job.orgが設定されていません。"
        else:
            abort(400)
        return _notice_redirect("/admin/maintenance", message)

    @bp.get("/admin/tasks")
    @teacher_only
    def tasks():
        from carte import load_materials
        from lesson_operations import dashboard_data, tenant_scope
        from storage import load_json

        items = [m for m in load_materials() if m.get("active", True)]
        groups = [
            {
                "title": "動画がない曲",
                "note": "生徒が開いても動画が出ません。動画を追加するか、非公開にしてください。",
                "rows": [m for m in items if not m.get("video")],
            },
            {
                "title": "アーティスト名が未記入",
                "note": "アーティスト名での検索ができません。",
                "rows": [m for m in items if not m.get("artist")],
            },
            {
                "title": "形態が未設定",
                "note": "弾き語り・ソロ弾きなどの絞り込みに使われます。",
                "rows": [m for m in items if not m.get("kind")],
            },
        ]
        picks = [m for m in items if not m.get("artist") and m.get("id") in ARTIST_SUGGESTIONS]
        with tenant_scope("kanto"):
            approved = load_json("carte:song_groups", default={})
        if not isinstance(approved, dict):
            approved = {}
        from carte import _song_key

        def _key(m):
            return _song_key(m.get("title", ""), m.get("instrument", ""), m.get("kind", ""))

        seen_titles = {}
        for m in items:
            seen_titles[_key(m)] = seen_titles.get(_key(m), 0) + 1
        blocked = {m["id"] for m in items if seen_titles.get(_key(m), 0) > 1}
        groups_c = song_group_candidates(items)
        groups_new = [g for g in groups_c if g["key"] not in approved]
        groups_done = [g for g in groups_c if g["key"] in approved]
        fixes = [
            m
            for m in items
            if m.get("id") in ARTIST_FIXES
            and str(m.get("artist", "")).strip() != ARTIST_FIXES[m["id"]]
        ]
        return render_template_string(
            TASKS_HTML,
            style=BASE_STYLE,
            dashboard=dashboard_data(),
            groups=groups,
            picks=picks,
            suggestions=ARTIST_SUGGESTIONS,
            fixes=fixes,
            repairs=ARTIST_FIXES,
            groups_c=groups_c,
            blocked=blocked,
            groups_new=groups_new,
            groups_done=groups_done,
            approved=approved,
            notice=request.args.get("notice", ""),
            total=len(items),
        )

    @bp.post("/admin/tasks/artists")
    @teacher_only
    def tasks_artists():
        from carte import load_materials, update_material

        picked = [int(x) for x in request.form.getlist("ids") if str(x).isdigit()]
        force = request.form.get("force", "") == "1"
        all_materials = load_materials(force=True, include_inactive=True)
        materials = {m["id"]: m for m in all_materials}
        remaining = 0
        done = 0
        failed = []
        started = time.monotonic()
        for index, song_id in enumerate(picked):
            if time.monotonic() - started > 18:
                remaining = len(picked) - index
                break
            current = materials.get(song_id)
            if force:
                name = ARTIST_FIXES.get(song_id, "")
            else:
                name = ARTIST_SUGGESTIONS.get(song_id, "")
            if not current or not name:
                continue
            if not force and current.get("artist"):
                continue
            values = {
                key: current.get(key, "")
                for key in ("title", "instrument", "kind", "video", "note", "genre")
            }
            values["artist"] = name
            item, error = update_material(song_id, values, "update", all_materials)
            if error:
                failed.append("ID %s: %s" % (song_id, error))
            else:
                done += 1
        message = ("%d曲を修正しました。" if force else "%d曲にアーティスト名を登録しました。") % done
        if remaining:
            message += " 残り%d曲は、もう一度ボタンを押してください。" % remaining
        if failed:
            message += " 失敗 " + str(len(failed)) + "件: " + " / ".join(failed[:2])
        return _notice_redirect("/admin/tasks", message)

    @bp.post("/admin/tasks/groups")
    @teacher_only
    def tasks_groups():
        from carte import load_materials
        from lesson_operations import tenant_scope
        from storage import save_json

        keys = set(request.form.getlist("keys"))
        items = [m for m in load_materials() if m.get("active", True)]
        saved = {}
        for group in song_group_candidates(items):
            if group["key"] in keys:
                saved[group["key"]] = [m["id"] for m in group["rows"]]
        with tenant_scope("kanto"):
            save_json("carte:song_groups", saved)
        message = "%d組をまとめました。" % len(saved)
        return _notice_redirect("/admin/tasks", message)

    return bp


# オンライン用が有効なときだけ、上のメニューに「オンラインの日程」を足す。
def _add_online_nav():
    from tenant_config import TENANT_NAMES

    if "online" not in TENANT_NAMES:
        return
    for _key, _value in list(globals().items()):
        if _key.isupper() and isinstance(_value, str) and "['/kanto/admin/panel','関東の日程']," in _value:
            globals()[_key] = _value.replace("['/kanto/admin/panel','関東の日程'],", "['/kanto/admin/panel','関東の日程'],['/online/admin/panel','オンラインの日程'],")


_add_online_nav()
