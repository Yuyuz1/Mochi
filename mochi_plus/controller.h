#pragma once
// All assets stay on the device. The browser talks only to this ESP32.
const char INDEX_HTML[] PROGMEM = R"html(<!doctype html>
<html lang="zh-CN"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#fafafa"><link rel="icon" href="data:,"><title>Mochi · 屏幕控制</title>
<style>
:root{--fg:#1c1c1e;--sub:#707076;--line:#e8e8eb;--base:#fafafa;--surface:#fff;--soft:#eeeef0;--track:#ededf0;--on:#21865a;--alert:#97501c;color-scheme:light}
*{box-sizing:border-box}body{margin:0;background:var(--base);color:var(--fg);font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;-webkit-font-smoothing:antialiased;font-variant-numeric:tabular-nums}main{max-width:520px;margin:auto;padding:calc(22px + env(safe-area-inset-top)) 20px calc(26px + env(safe-area-inset-bottom))}button,select,input{font:inherit;color:inherit;min-width:0;margin:0;cursor:pointer;touch-action:manipulation}button,select{border:0;background:none;padding:0}button:disabled,select:disabled,input:disabled{cursor:default;opacity:.6}button:focus-visible,select:focus-visible,input:focus-visible{outline:2px solid #5489d5;outline-offset:3px}button:active:not(:disabled){opacity:.62}[hidden]{display:none!important}svg{width:20px;height:20px;display:block;flex-shrink:0}h1,h2,p{margin:0}h1{font-weight:620;font-size:23px;letter-spacing:-.8px}h2{margin:21px 2px 9px;font-weight:570;font-size:13px;color:var(--sub)}.row,header,button,.end,.mark{display:flex;align-items:center;gap:10px}.fill{flex:1;min-width:0}.mark{justify-content:center;width:34px;height:34px;background:var(--fg);color:var(--surface);border-radius:10px}.mark svg{width:23px;height:23px}#net{min-height:38px;gap:7px;font-size:13px;color:var(--sub)}#net:before,.dot:before{content:"";width:7px;height:7px;border-radius:50%;background:#a7a7ae}#net.live:before,.dot.live:before{background:var(--on)}.dot{display:inline-flex;align-items:center;gap:7px}.tabs{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));padding:4px;gap:4px;margin:22px 0 14px;background:var(--soft);border-radius:13px}.tabs button{justify-content:center;min-height:40px;gap:6px;white-space:nowrap;color:var(--sub);font-size:14px;font-weight:530;border-radius:10px}.tabs button[aria-pressed=true]{background:var(--surface);color:var(--fg);box-shadow:0 1px 3px #00000014,0 0 0 .5px #00000007}.tabs svg{width:18px;height:18px}
section{background:var(--surface);border:1px solid var(--line);border-radius:18px;padding:0 17px}.preview{display:grid;align-items:center;min-height:202px;text-align:center}#clock{padding:20px 0}#day{font-weight:500;color:var(--sub);font-size:14px}#hour{font-size:clamp(62px,19vw,84px);font-weight:530;line-height:1.17;letter-spacing:-.055em;margin:1px 0 10px}#sky{display:flex;align-items:center;justify-content:center;gap:8px;font-size:15px}#sky small{font-size:13px;color:var(--sub)}#sky svg{width:21px;height:21px}#weatherText:not(:empty){color:var(--sub);padding-left:2px}.row{min-height:56px;font-size:14px}.row+.row,.line{border-top:1px solid var(--line)}.row>svg{color:var(--sub);width:18px;height:18px}.end,output{font-size:14px;color:var(--sub)}.end{margin-left:auto;gap:4px}.select{position:relative;display:flex;align-items:center}.select svg{pointer-events:none;position:absolute;right:0;width:14px;height:14px;color:var(--sub)}select{appearance:none;-webkit-appearance:none;font-size:14px;text-align:right;min-height:44px;padding:0 19px 0 6px;background:transparent;color:var(--sub)}#brightness{appearance:none;-webkit-appearance:none;display:block;width:100%;height:30px;background:transparent;margin:-6px 0 13px;touch-action:pan-y}#brightness::-webkit-slider-runnable-track{height:5px;border-radius:8px;background:linear-gradient(to right,var(--fg) var(--pct),var(--track) var(--pct))}#brightness::-moz-range-track{height:5px;background:var(--track);border-radius:8px}#brightness::-moz-range-progress{background:var(--fg);height:5px;border-radius:8px}#brightness::-webkit-slider-thumb{appearance:none;-webkit-appearance:none;width:21px;height:21px;margin-top:-8px;border-radius:50%;background:white;box-shadow:0 1px 5px #0003,0 0 0 .5px #0002}#brightness::-moz-range-thumb{width:20px;height:20px;background:#fff;box-shadow:0 1px 5px #0002;border:1px solid #eee;border-radius:50%}#sync{min-height:34px;padding:0 13px;background:var(--base);border:1px solid var(--line);border-radius:10px;font-size:13px;font-weight:500}#sync svg{width:15px;height:15px}#light{justify-content:center;min-width:38px;min-height:38px;margin-right:-8px;color:var(--sub)}#light[aria-pressed=true]{color:var(--fg)}#light svg{width:17px;height:17px}#note,#feedback,#pair{font-size:13px;color:var(--sub);margin:10px 3px 0;line-height:1.65}#pair,#feedback.error{color:var(--alert)}#feedback{margin-top:0}#feedback:not(:empty){margin-top:8px}.demo{background:var(--soft);font-size:12px;padding:6px 12px;color:var(--sub);text-align:center}
@media(max-width:355px){main{padding-left:13px;padding-right:13px}section{padding:0 13px}.preview{min-height:180px}.row{gap:8px}.tabs{margin-top:15px}.tabs button{gap:4px;font-size:13px}.tabs svg{width:16px;height:16px}.row,.end,select,output{font-size:13px}}
@media(prefers-color-scheme:dark){:root{--fg:#f3f3f4;--sub:#aaaab0;--line:#343436;--base:#171718;--surface:#202022;--soft:#2c2c2e;--track:#39393d;--on:#55bb83;--alert:#ecaf72;color-scheme:dark}.tabs button[aria-pressed=true]{background:#4b4b4f}#sync{background:var(--soft)}select option{background:var(--surface)}}
.preview.sound{background:#050816;border-color:#15192b;padding:0;overflow:hidden;min-width:0;min-height:204px}
#music{position:relative;min-width:0;height:220px;background:radial-gradient(ellipse at 50% 64%,#0c1633 0%,transparent 68%)}
#spectrum{display:grid;grid-template-columns:repeat(16,1fr);align-items:end;justify-items:center;width:88%;max-width:342px;height:148px;margin:16px auto 0}
#spectrum:not(.live){align-items:center}
#spectrum i{position:relative;width:71.43%;height:6px;border-radius:9px;color:rgb(var(--tone));background:linear-gradient(#ffffff47,transparent 35%,#080d426e),currentColor;opacity:.62}
#spectrum.live i{height:var(--h);opacity:1;border-radius:10px 10px 4px 4px;box-shadow:0 0 15px rgba(var(--tone),.22)}
#spectrum.live i:before,#spectrum.live i:after{position:absolute;content:"";left:0;width:100%;border-radius:4px}
#spectrum.live i:before{bottom:calc(100% + var(--gap));height:3px;background:linear-gradient(#ffffff76,#ffffff76),currentColor}
#spectrum.live i:after{top:calc(100% + 4px);height:19px;background:linear-gradient(rgba(var(--tone),.21),rgba(var(--tone),0))}
#pulse{position:absolute;bottom:15px;inset-inline:0;justify-content:center;color:#e9ecf5;font-size:13px;letter-spacing:.04em}
#pulse:not(.live){bottom:78px}
#pulse.live:before{background:#61ecc8;box-shadow:0 0 8px #56dacc88}#pulse:before{background:#838fa6}
.tabs{grid-template-columns:repeat(5,minmax(0,1fr));margin:16px 0 14px;gap:2px}
.tabs button{flex-direction:column;min-height:56px;gap:4px;font-size:12px}
.tabs svg{height:19px;width:19px}
.tabs button.finished{position:relative}
.tabs button.finished:after{content:'';position:absolute;top:7px;right:10%;width:7px;height:7px;border-radius:50%;background:#f36355}
@media(max-width:378px){.tabs .extra{display:none}}
@media(max-width:309px){.tabs .tight{display:none}}
.preview.tool{display:block;min-width:0;padding:0;overflow:hidden}
.actions{display:flex;align-items:center;justify-content:center;padding:14px;gap:10px}
.tool button{font-size:14px;font-weight:530;justify-content:center;background:var(--soft);border-radius:11px;min-height:41px}
.actions button{flex:1}
.tool .primary{background:var(--fg);color:var(--surface)}
.tool .plain{background:none;color:var(--sub)}
#toggle{flex:1.7}
#dial{background:radial-gradient(ellipse at 50% 95%,#192136,transparent 68%),#101522;display:grid;justify-items:center;align-items:center;padding:18px 0}
#ring,#digits{grid-area:1/1}
#ring{width:202px;height:202px;transform:rotate(-90deg)}
#digits{color:#bdc5db;font-size:13px}
#phase{color:var(--accent);font-weight:550;font-size:14px}
#remaining{font-size:51px;color:#fff;line-height:1.35;font-weight:600;letter-spacing:-.045em;margin:0 2px 1px 0}
#duration{border-top:1px solid var(--line);padding:0 16px}
summary{list-style:none;cursor:pointer}
summary::-webkit-details-marker{display:none}
details[open] summary svg{transform:rotate(180deg)}
#fields{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-bottom:15px}
#fields label{font-size:12px;color:var(--sub);min-width:0}
#fields input{border:1px solid var(--line);background:var(--base);color:var(--fg);font-size:16px;border-radius:10px;width:100%;padding:8px;text-align:center;margin-top:5px;appearance:textfield}
#fields button,#fields p{grid-column:1/-1}
#fields p,#photoMsg{color:var(--sub);font-size:13px}
#imageBox{background:radial-gradient(ellipse at 50% 63%,#222c48,#101522 94%);padding:14px 0;display:grid;justify-items:center;align-items:center;min-height:231px}
#empty{color:#d2daee;font-size:15px}
#empty svg{margin:0 auto 12px;color:#a1b3de;width:42px;height:42px;stroke-width:1.15}
#empty small{display:block;color:#a0abc6;margin-top:6px}
#canvas{width:min(88%,240px);border-radius:12px;box-shadow:0 4px 16px #0003}
#photo .row{margin:0 16px}
#photo .actions{padding-top:0}
#photoMsg{padding:12px 12px 0}
#photoMsg.error,#fields p.error{color:var(--alert)}
#photo .clear{display:flex;justify-content:center;border-top:1px solid var(--line);padding:3px 0}
#clearPic{font-size:13px;color:#d1443f}
#progress{display:block;width:calc(100% - 32px);height:8px;accent-color:var(--fg);margin:0 auto 12px}
#cancel{margin:0 auto 10px;min-width:98px}
@media(prefers-color-scheme:dark){#clearPic{color:#ff8681}}
.preview.robot{background:#080818;overflow:hidden;border-color:#141627;padding:0;min-width:0}
#portrait{display:flex;justify-content:center;align-items:center;height:192px;background:radial-gradient(ellipse closest-side,#122047,transparent)}
#portrait svg{width:224px;height:100%;filter:drop-shadow(0 0 9px #438dff44)}
#moods{display:grid;grid-template-columns:repeat(6,1fr);gap:3px;padding:0 8px 10px}
#moods button{flex-direction:column;gap:3px;padding:3px 0 6px;color:#bcc1d9;font-size:12px;border:1px solid transparent;border-radius:11px}
#moods svg{width:100%;height:32px}
#moods button[aria-pressed=true]{color:#fff;border-color:#8caeff;background:#24325a}
@media(max-width:310px){#moods{padding:0 4px 8px;gap:0}}
@media(prefers-reduced-motion:no-preference){
#portrait svg{animation:bob 3s ease-in-out infinite}
#portrait .blink{transform-origin:center;transform-box:fill-box;animation:blink 4s linear infinite}
#portrait .accent{animation:twinkle 2s ease-in-out infinite}
@keyframes bob{50%{transform:translateY(-4px)}}@keyframes blink{0%,45%,51%,100%{transform:scaleY(1)}48%{transform:scaleY(.08)}}@keyframes twinkle{50%{opacity:.45}}}
</style></head>
<body><main>
<header><span class="mark" data-icon="monitor"></span><h1 class="fill">Mochi</h1><button id="net" title="重新连接" aria-live="polite">连接中</button></header>
<div class="tabs" role="group" aria-label="切换屏幕页面">
<button data-mode="clock" data-icon="clock" aria-pressed="true" disabled><span><span class="tight">时钟</span>天气</span></button>
<button data-mode="face" data-icon="face" aria-pressed="false" disabled>Mochi</button>
<button data-mode="photo" data-icon="image" aria-pressed="false" disabled><span><span class="extra">自定义</span>图片</span></button>
<button data-mode="focus" data-icon="timer" aria-pressed="false" disabled>番茄钟</button>
<button data-mode="music" data-icon="wave" aria-pressed="false" disabled><span><span class="tight">音乐</span>律动</span></button></div>
<section id="preview" class="preview" aria-label="当前页面">
<div id="clock"><p id="day">本机时间</p><div id="hour">--:--</div><div id="sky"><small>正在读取天气</small></div></div>
<div id="face" hidden><div id="portrait" aria-hidden="true"></div>
<div id="moods" role="group" aria-label="选择 Mochi 表情"></div></div>
<div id="photo" hidden>
<div id="imageBox">
<div id="empty" data-icon="image"><span id="imageTitle">小屏还没有图片</span><small>240 × 240 像素</small></div>
<canvas id="canvas" width="240" height="240" hidden aria-label="图片预览"></canvas>
</div>
<input type="file" accept="image/jpeg,image/png,image/webp" hidden id="file">
<p id="photoMsg" role="status"></p>
<div class="row"><label class="fill" for="fit" style="text-align:left">显示方式</label><div class="select" data-icon="down"><select id="fit"><option value="cover">居中填满</option><option value="contain">完整显示</option></select></div></div>
<div class="actions" id="sendActions"><button id="choose">选择图片</button><button id="upload" class="primary" disabled>上传到小屏</button></div>
<progress id="progress" max="40" value="0" hidden></progress>
<button id="cancel" hidden>取消上传</button>
<div class="clear" id="clearRow" hidden><button id="clearPic" class="plain">清除小屏图片</button></div>
</div>
<div id="focus" hidden>
<div id="dial">
<svg id="ring" viewBox="0 0 204 204" fill="none" stroke-width="8" aria-hidden="true">
<circle cx="102" cy="102" r="96" stroke="#2e384e"/><circle id="arc" cx="102" cy="102" r="96" pathLength="100" stroke="var(--accent)" stroke-linecap="round"/></svg>
<div id="digits"><div id="phase">专注</div><div id="remaining" role="timer">25:00</div><div id="rounds">已完成 0 轮</div></div>
</div>
<div id="timerActions" class="actions"><button id="reset" class="plain">重置</button><button id="toggle" class="primary">开始专注</button><button id="skip" class="plain">跳过</button></div>
<details id="duration"><summary class="row">时长设置<span class="end" id="minutes"></span><span data-icon="down"></span></summary>
<form id="fields">
<label>专注<input type="number" inputmode="numeric" min="1" max="90" required id="work"></label>
<label>短休息<input type="number" inputmode="numeric" min="1" max="30" required id="short"></label>
<label>长休息<input type="number" inputmode="numeric" min="1" max="60" required id="long"></label>
<p id="limits"></p><button id="saveTime">保存时长</button>
</form></details>
</div>
<div id="music" hidden><div id="spectrum" aria-hidden="true"></div><span class="dot" id="pulse" role="status">等待音源</span></div>
</section>
<p id="pair" hidden>屏幕正在显示配对信息。点上方任一页面即可切换。</p>
<h2>显示设置</h2>
<section>
<div class="row"><span data-icon="sun"></span><label class="fill" for="brightness">屏幕亮度</label><output id="level" for="brightness">—</output><button id="light" data-icon="power" aria-label="关闭背光" disabled></button></div>
<input id="brightness" type="range" value="0" min="0" max="100" style="--pct:0%" disabled>
<div class="row line"><span data-icon="pages"></span><label class="fill" for="home">开机显示</label><div class="select" data-icon="down"><select id="home" disabled><option value="clock">时钟天气</option><option value="face">Mochi</option><option value="photo">自定义图片</option></select></div></div>
<div class="row"><span data-icon="clock"></span><span class="fill" id="timeStatus">同步时间</span><button id="sync" data-icon="sync" disabled>立即校时</button></div>
</section>
<p id="feedback" role="status"></p>
<h2>连接与数据</h2>
<section><div class="row"><span data-icon="usb"></span><span class="fill">Windows 助手</span><span class="end dot" id="link">等待连接</span></div>
<div class="row"><span data-icon="bt"></span><span class="fill">小屏蓝牙</span><span id="ble" class="end">—</span></div>
<div id="soundSource" class="row" hidden><span data-icon="wave"></span><span class="fill">声音来源</span><span id="sourceName" class="end">等待连接</span></div>
<div id="weatherRow" class="row"><span data-icon="cloud"></span><span class="fill">天气</span><span class="end" id="weather">暂无数据</span></div></section>
<p id="note">通过蓝牙或 USB 连接桌面助手，即可同步天气。</p>
</main><script>
'use strict';
const $=id=>document.getElementById(id),paths={
monitor:'M5 4h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2 M8 21h8 M12 18v3 M7 10l3 3 6-6',
clock:'M12 7v5l3.5 2 M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0',
face:'M7 3h10q4 0 4 4v10q0 4-4 4H7q-4 0-4-4V7q0-4 4-4 M8 9v2 M16 9v2 M9 15q3 3 6 0',
image:'M6 3h12q3 0 3 3v12q0 3-3 3H6q-3 0-3-3V6q0-3 3-3 M3 17l5-5 4 4 5-6 4 5 M10 8a1.4 1.4 0 1 0-2.8 0 1.4 1.4 0 1 0 2.8 0',
timer:'M9 2h6 M12 2v3 M18 7l2-2 M12 9v4l2 1 M20 13a8 8 0 1 1-16 0 8 8 0 1 1 16 0',
bt:'M5 6l13 11-6 5V2l6 5L5 18',
wave:'M3 10v4 M7.5 6v12 M12 3v18 M16.5 7v10 M21 10v4',
sun:'M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0 M12 2v2 M12 20v2 M2 12h2 M20 12h2 M5 5l1.5 1.5 M17.5 17.5L19 19 M5 19l1.5-1.5 M17.5 6.5L19 5',
cloud:'M7 18a5 5 0 0 1-.3-10 6 6 0 0 1 11.4 2A4 4 0 0 1 18 18Z',
part:'M8.5 20a4.5 4.5 0 1 1 1-8.9 5.5 5.5 0 0 1 10.4 1.7A3.7 3.7 0 0 1 19 20Z M4.8 12A5 5 0 0 1 12 7 M8 2v1 M2 5l1 .7 M1 10h1 M13 3l-.6 1',
rain:'M6 15a4 4 0 0 1 0-8 6 6 0 0 1 11.7 1A3.5 3.5 0 0 1 18 15 M9 14l-2 5 M14 14l-3 7 M18 18l-1 2',
snow:'M12 2v20 M3.3 7l17.4 10 M3.3 17L20.7 7 M9 4l3 3 3-3 M9 20l3-3 3 3 M4 10l4-1-1-4 M17 19l-1-4 4-1 M4 14l4 1-1 4 M17 5l-1 4 4 1',
fog:'M4 6h12 M8 10h13 M3 14h12 M6 18h14',
storm:'M6 15a4 4 0 0 1 0-8 6 6 0 0 1 11.7 1A3.5 3.5 0 0 1 18 15 M13 11l-4 6h5l-3 5',
pages:'M5 4h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2 M9 5v14',
sync:'M20 9a8 8 0 0 0-14-3L3 9 M3 4v5h5 M4 15a8 8 0 0 0 14 3l3-3 M21 20v-5h-5',
usb:'M9 3v5 M15 3v5 M6 8h12v3a6 6 0 0 1-12 0z M12 17v4',
down:'M6 9l6 6 6-6',power:'M12 2v10 M6.5 5.5a8.5 8.5 0 1 0 11 0'};
function icon(k){return `<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[k]}"/></svg>`}
document.querySelectorAll('[data-icon]').forEach(el=>el.insertAdjacentHTML('afterbegin',icon(el.dataset.icon)));
const moods=['乖巧','开心','好奇','害羞','惊讶','困困'];
function portrait(n,k){
 const shy=n===3, round=n===4, sleepy=n===5, happy=n===1;
 const accent=['','M33 38l5 11 5 5-5 5-5 11-5-11-5-5 5-5zM201 34l5 13 7 7-7 7-5 13-5-13-7-7 7-7z','M187 34c0-23 37-22 33 0-2 11-17 9-17 22m0 14v1','M177 58C144 40 163 25 177 38C191 25 210 40 177 58','M39 52l-16-9M55 42l-9-16M185 42l9-16M201 52l16-9','M146 80h12l-12 12h12M165 55h17l-17 17h17M190 22h25l-25 25h25'][n];
 const mouth=['M103 155q17 17 34 0','M102 157a18 13 0 1 0 36 0 18 13 0 1 0-36 0','M116 157a4 3 0 1 0 8 0 4 3 0 1 0-8 0','M105 155q8 12 15 2 7 10 15-2','M110 167a10 13 0 1 0 20 0 10 13 0 1 0-20 0','M116 164a4 4 0 1 0 8 0 4 4 0 1 0-8 0'][n];
 const cheek=shy?23:15;
 let svg='<svg aria-hidden="true" viewBox="0 10 240 190" stroke-linecap="round" stroke-linejoin="round"><linearGradient id="'+k+'" x2="0" y2="1"><stop stop-color="'+(shy?'#b078ff':'#4197ff')+'"/><stop offset="1" stop-color="'+(shy?'#ff93c7':'#56fff0')+'"/></linearGradient>';
 for(const x of [68,172]){
  const tilt=n===2?(x===68?-12:12):0;
  svg+='<g transform="translate('+x+' '+(106+tilt)+')">';
  if(happy||sleepy)svg+='<path d="'+(happy?'M-23 8q23-47 46 0':'M-22 7q22 21 44 0')+'" fill="none" stroke="'+(happy?'#61fff1':'#beafff')+'" stroke-width="'+(happy?13:10)+'"/>';
  else{
   const scale=shy ? .87 : tilt>0 ? .82 : tilt<0 ? 1.09 : 1;
   svg+='<g transform="scale('+scale+')"><g class="blink"><ellipse rx="'+(round?37:28)+'" ry="37" fill="url(#'+k+')"/><ellipse cy="-2" rx="'+(round?19:17)+'" ry="'+(round?21:24)+'" fill="#112456"/><circle cx="-8" cy="-14" r="8" fill="white"/><circle cx="8" cy="9" r="3" fill="#baffe9"/></g></g>';
   if(tilt<0)svg+='<path d="M-12-52q12-8 24 0" stroke="#56fff0" stroke-width="6" fill="none"/>';
  }
  svg+='</g><g transform="translate('+(x<100?46:194)+' '+(154+tilt)+')"><ellipse rx="'+cheek+'" ry="'+(shy?9:5)+'" fill="#ff80a1"/>';
  if(shy)svg+='<path d="M-14 4l4-8M-2 4l4-8M10 4l4-8" stroke="#ff407b" stroke-width="3"/>';
  svg+='</g>';
 }
 return svg+'<path d="'+mouth+'" stroke="#eafdff" stroke-width="5" fill="'+(happy?'#ff7b93':sleepy||n===2?'#eafdff':'none')+'"/><path d="'+accent+'" class="accent" stroke="'+(sleepy?'#beafff':shy?'#ff80a1':'#ffda76')+'" stroke-width="'+(happy||sleepy?4:6)+'" fill="'+(shy?'#ff80a1':happy?'#fff6bb':'none')+'"/></svg>';
}
moods.forEach((name,i)=>{
 const b=document.createElement('button');b.disabled=true;b.dataset.face=i;
 b.innerHTML=portrait(i,'f'+i)+name;b.onclick=()=>change('face',i);
 $('moods').appendChild(b);
});
let current={},lastLight=80,editing=false,pending=0,queue=Promise.resolve(),notice,online=false;
function status(message='',error=false){clearTimeout(notice);$('feedback').textContent=message;$('feedback').classList.toggle('error',error);if(message&&!error)notice=setTimeout(()=>status(),3200)}
function connection(ok){
 online=ok;$('net').textContent=ok?'已连接':'断开 · 重试';$('net').classList.toggle('live',ok);
 document.querySelectorAll('main button:not(#net),input,select').forEach(el=>el.disabled=!ok||sending);
 $('net').disabled=sending;
 photoButtons();
}
function schedule(fn){pending++;queue=queue.then(fn).catch(e=>{if(!e.rejected)connection(false);status(e.rejected?'设备未接受设置，请稍后重试。':'无法连接屏幕，请检查 Mochi 热点。页面上的读数可能已过期。',true)}).finally(()=>pending--);return queue}
async function api(path,body){
 const ctrl=new AbortController(),timer=setTimeout(()=>ctrl.abort(),6000);
 try{
  const options={signal:ctrl.signal,cache:'no-store'};
  if(body)Object.assign(options,{method:'POST',headers:{'Content-Type':'text/plain'},body});
  const r=await fetch('/api/'+path,options);if(!r.ok)throw {rejected:true};
  const value=await r.json();if(value.ok===false)throw {rejected:true};
  return value;
 }finally{clearTimeout(timer)}
}
// Only a 240 × 240 RGB565 image leaves the browser. No file metadata is sent.
const canvas=$('canvas'),ctx=canvas.getContext('2d',{willReadFrequently:true}),photoAPI=op=>api('photo','PHOTO '+op);
let source=null,sending=false,decoding=false,cancelled=false,committing=false,previewId='';
function photoNote(text,error=false){$('photoMsg').textContent=text;$('photoMsg').classList.toggle('error',error)}
function photoButtons(){
 $('clearRow').hidden=!current.photo||sending;
 $('sendActions').hidden=sending;
 $('progress').hidden=$('cancel').hidden=!sending;
 $('cancel').disabled=!sending||cancelled||committing;
 $('fit').disabled=$('choose').disabled=$('clearPic').disabled=!online||sending||decoding||current.storage===false;
 $('upload').disabled=$('choose').disabled||!source||!!previewId&&previewId===current.photoId;
 $('upload').textContent=current.photo?'替换小屏图片':'上传到小屏';
 $('choose').textContent=source?'重新选择':'选择图片';
 $('imageTitle').textContent=current.photo?'小屏已保存一张图片':'小屏还没有图片';
 if(current.storage===false)photoNote('小屏图片存储不可用。',true);
 $('empty').hidden=!!source;canvas.hidden=!source;
}
function drawPhoto(){
 if(!source)return;
 const w=source.naturalWidth,h=source.naturalHeight;
 const scale=240/($('fit').value==='cover'?Math.min(w,h):Math.max(w,h));
 ctx.fillStyle='#101522';ctx.fillRect(0,0,240,240);
 ctx.imageSmoothingQuality='high';
 ctx.drawImage(source,(240-w*scale)/2,(240-h*scale)/2,w*scale,h*scale);
 previewId='';photoNote('上传预览 · 240 × 240 像素');photoButtons();
}
$('choose').onclick=()=>$('file').click();
$('file').onchange=async e=>{
 const file=e.target.files[0];e.target.value='';if(!file)return;
 const url=URL.createObjectURL(file),pic=new Image();
 decoding=true;photoButtons();photoNote('正在读取图片…');
 try{
  await new Promise((resolve,reject)=>{pic.onload=resolve;pic.onerror=reject;pic.src=url});
  source=pic;drawPhoto();
 }catch{photoNote('无法读取这张图片，请选择 JPG、PNG 或 WebP。',true)}
 finally{URL.revokeObjectURL(url);decoding=false;photoButtons()}
};
$('fit').onchange=drawPhoto;
function pixels(){
 const data=ctx.getImageData(0,0,240,240).data,bytes=new Uint8Array(115200);
 for(let p=0,j=0;p<data.length;p+=4){
  const v=(data[p]>>3)<<11|(data[p+1]>>2)<<5|data[p+2]>>3;
  bytes[j++]=v&255;bytes[j++]=v>>8;
 }
 let crc=-1;
 for(const b of bytes){
  crc^=b;
  for(let i=0;i<8;i++)crc=(crc>>>1)^((crc&1)?0xedb88320:0);
 }
 return {bytes,id:((~crc)>>>0).toString(16).padStart(8,'0')};
}
$('cancel').onclick=()=>{cancelled=true;photoButtons();photoNote('正在取消…')};
$('upload').onclick=()=>{
 if(!source||sending||!online)return;
 sending=true;cancelled=committing=false;$('progress').value=0;connection(true);
 photoNote('正在准备上传…');
 schedule(async()=>{
  let started=false;
  try{
   const {bytes,id}=pixels();
   await photoAPI('BEGIN '+id);started=true;
   for(let pos=0;pos<bytes.length&&!cancelled;pos+=2880){
    const block=bytes.subarray(pos,pos+2880);
    await photoAPI('DATA '+pos+' '+btoa(String.fromCharCode(...block)));
    $('progress').value=pos/2880+1;
    if(!cancelled)photoNote('正在上传 · '+Math.floor($('progress').value*2.5)+'%');
   }
   if(cancelled){await photoAPI('CANCEL');started=false;photoNote('已取消上传。');return}
   committing=true;photoButtons();photoNote('正在校验图片…');
   await photoAPI('END');started=false;
   await refresh();
   if(current.photoId!==id)throw {rejected:true};
   previewId=id;photoNote('已保存到小屏，断电后仍可显示。');
  }catch(e){
   if(started)try{await photoAPI('CANCEL')}catch{}
   photoNote(committing?'请检查小屏是否已保存图片。':'上传中断，请检查连接后重试。',true);
   throw e;
  }finally{sending=false;connection(online)}
 });
};
$('clearPic').onclick=()=>{
 if(!confirm('要清除小屏中保存的图片吗？'))return;
 schedule(async()=>{
  await photoAPI('CLEAR');await refresh();
  if(previewId){source=null;previewId='';ctx.clearRect(0,0,240,240)}
  photoNote('已清除小屏图片。');photoButtons();
 });
};
const stages=['work','short','long'],stageNames=['专注','短休息','长休息'];
let edited=false,timerBusy=false;
function showTimer(t){
 const i=stages.indexOf(t.phase),run=t.status==='running',paused=t.status==='paused',done=t.status==='done';
 const name=stageNames[i],locked=run||paused;
 $('dial').style.setProperty('--accent',i?'#57dabb':'#ff7368');
 $('phase').textContent=done?(i?'专注完成':'休息结束'):name+(paused?' · 已暂停':run?'中':'');
 $('remaining').textContent=[Math.floor(t.left/60),t.left%60].map(n=>String(n).padStart(2,'0')).join(':');
 $('rounds').textContent='已完成 '+t.rounds+' 轮';
 $('arc').setAttribute('stroke-dasharray',(100*t.left/(t.times[i]*60))+' 101');
 $('toggle').textContent=run?'暂停':paused?'继续':'开始'+name;
 $('minutes').textContent=t.times.join(' / ')+' 分钟';
 $('limits').textContent=locked?'请先重置或结束本阶段，再修改时长。':'每完成 4 轮专注，进入一次长休息。';
 document.querySelectorAll('#timerActions button').forEach(b=>b.disabled=!online||timerBusy||sending);
 $('saveTime').disabled=!online||timerBusy||locked||sending;
 if(locked)edited=false;
 stages.forEach((id,j)=>{
  const input=$(id);input.disabled=$('saveTime').disabled;
  if(!edited&&document.activeElement!==input)input.value=t.times[j];
 });
}
function timerAction(action,extra=''){
 if(timerBusy||sending||!online)return;
 timerBusy=true;showTimer(current.focus);
 schedule(async()=>{
  await api('focus?action='+action+extra);edited=false;
  await refresh();
  if(action==='set'){$('duration').open=false;status('已保存番茄钟时长。')}
 }).finally(()=>{timerBusy=false;showTimer(current.focus)});
}
$('fields').oninput=()=>{edited=true};
$('fields').onsubmit=e=>{e.preventDefault();timerAction('set',stages.map(id=>'&'+id+'='+Number($(id).value)).join(''))};
$('toggle').onclick=()=>timerAction(current.focus.status==='running'?'pause':'start');
$('skip').onclick=()=>timerAction('skip');
$('reset').onclick=()=>timerAction('reset');
function updateTime(){const d=new Date();$('day').textContent=`${d.getMonth()+1}月${d.getDate()}日　星期${'日一二三四五六'[d.getDay()]}`;$('hour').textContent=d.toTimeString().slice(0,5)}
function conditions(code){if(code===0)return ['sun','晴'];if(code===1||code===2)return ['part',code===1?'少云':'多云'];if(code===3)return ['cloud','阴'];if(code===45||code===48)return ['fog','雾'];if(code>=95)return ['storm','雷阵雨'];if(code===85||code===86)return ['snow','阵雪'];if(code>=71&&code<=77)return ['snow',({71:'小雪',73:'中雪',75:'大雪'})[code]||'雪'];if(code>=51)return ['rain',({51:'毛毛雨',53:'毛毛雨',55:'毛毛雨',56:'冻雨',57:'冻雨',61:'小雨',63:'中雨',65:'大雨',66:'冻雨',67:'冻雨'})[code]||'阵雨'];return ['cloud','']}
function level(n){$('level').textContent=n+'%';$('brightness').style.setProperty('--pct',n+'%')}
// A still illustration. Only status flags are requested from the device.
const colors=[[67,245,192],[37,217,250],[71,143,255],[128,106,255],[193,123,255]];
const heights=[40,68,86,61,37,50,70,56,38,26,42,63,49,28,34,19];
const gaps=[5,9,6,13,9,5,7,12,9,6,9,5,12,9,4,8];
heights.forEach((height,i)=>{
 const t=i*4/15,k=Math.min(3,Math.floor(t));
 const tone=colors[k].map((v,j)=>Math.round(v+(colors[k+1][j]-v)*(t-k)));
 const bar=document.createElement('i');
 bar.style.cssText=`--tone:${tone};--h:${height}%;--gap:${gaps[i]}px`;
 $('spectrum').appendChild(bar);
});
function render(s){
 if(!['clock','face','photo','focus','music'].includes(s.mode))throw Error('Invalid mode');
 if(!sending&&!decoding&&(!source||previewId)&&s.photoId!==current.photoId){
  if(source&&s.photoId!==previewId){source=null;previewId='';ctx.clearRect(0,0,240,240)}
  photoNote(s.photo?'选择新图片可替换已保存的图片。':'支持 JPG、PNG 和 WebP');
 }
 current=s;if(!online)status();connection(true);updateTime();
 document.querySelectorAll('[data-mode]').forEach(b=>b.setAttribute('aria-pressed',String(s.mode===b.dataset.mode)));
 const music=s.mode==='music',face=s.mode==='face',photo=s.mode==='photo',timer=s.mode==='focus';
 $('photo').hidden=!photo;$('focus').hidden=!timer;
 $('preview').classList.toggle('tool',photo||timer);
 document.querySelector('[data-mode="focus"]').classList.toggle('finished',!timer&&s.focus.status==='done');
 if(timer)showTimer(s.focus);
 $('face').hidden=!face;$('preview').classList.toggle('robot',face);
 if(face){
  const index=Number.isInteger(s.face)&&moods[s.face]?s.face:0;
  if(+$('portrait').dataset.current!==index){
   $('portrait').dataset.current=index;$('portrait').innerHTML=portrait(index,'hero');
   document.querySelectorAll('#moods button').forEach((b,i)=>b.setAttribute('aria-pressed',String(i===index)));
  }
 }
 $('clock').hidden=s.mode!=='clock';$('pair').hidden=!s.pair;
 $('music').hidden=!music;$('soundSource').hidden=!music;$('weatherRow').hidden=s.mode!=='clock';$('preview').classList.toggle('sound',music);
 if(music){
   const playing=s.audio&&s.playing;
   $('sourceName').textContent=s.live?'Mochi 应用':s.online?'电脑默认播放设备':'等待连接';
   $('spectrum').classList.toggle('live',!!playing);
   $('pulse').classList.toggle('live',!!playing);
   $('pulse').textContent=playing?'正在跟随声音':s.audio?'等待声音':s.live||s.online?'等待频谱数据':'等待音源';
 }
 if(!editing){$('brightness').value=s.brightness;level(s.brightness)}if(s.brightness>0)lastLight=s.brightness;
 $('light').setAttribute('aria-pressed',String(s.brightness>0));$('light').setAttribute('aria-label',s.brightness?'关闭背光':'打开背光');
 if(document.activeElement!==$('home'))$('home').value=s.home;
 $('timeStatus').textContent=s.time?'时间已同步':'等待校时';$('link').textContent=s.usb?'USB 已连接':s.ble?'蓝牙已连接':'未连接';$('link').classList.toggle('live',s.online);
 $('ble').textContent=s.bt?'已开启':'未开启';
 const has=s.weather&&Number.isFinite(s.temp10)&&s.code>=0;
 if(has){const [glyph,desc]=conditions(s.code);$('sky').innerHTML=icon(glyph)+`<span>${(s.temp10/10).toFixed(1)} °C</span><span id="weatherText">${desc}</span>`}
 else $('sky').innerHTML='<small>暂无天气数据</small>';
 $('weather').textContent=has?(s.online?'已同步':'上次同步'):(s.city?'等待更新':'暂无数据');
 const connect='请通过蓝牙或 USB 连接桌面助手';
 $('note').textContent=face?'轻点切换表情。小屏会循环播放当前表情，无需连接电脑。':
  photo?'小屏可保存一张图片。手机仅将处理后的图片传给小屏，刷新网页后需要重新选图才能预览。':
  timer?'切换页面或断开连接，计时都会继续。每个阶段结束后，轻点开始进入下一阶段。重置会清零轮数。':
  music?(s.live||s.audio?'小屏实时显示 16 段频谱，左侧是低音，右侧是高音。网页仅显示示意图和播放状态。':'在手机或 Mac 的 Mochi 应用中启动音乐律动，或连接 Windows 助手播放音乐。网页仅显示状态。'):
  !s.online?connect+'以同步天气。':!has?'在桌面助手中设置天气位置，并确认电脑可以联网。':'天气由桌面助手同步，时间可用手机校准。';
}
async function refresh(){render(await api('state'))}
function change(key,value,message){schedule(async()=>{await api('set?'+new URLSearchParams({[key]:value}));await refresh();status(message)})}
function sync(manual){schedule(async()=>{const d=new Date();await api('time?epoch='+Math.floor(d.getTime()/1000)+'&offset='+(-d.getTimezoneOffset()));await refresh();if(manual)status('已按本机时间校准屏幕。')})}
document.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>change('mode',b.dataset.mode));
$('home').onchange=()=>{const value=$('home').value;$('home').blur();change('home',value,'已保存开机显示。')};
$('brightness').oninput=e=>{editing=true;level(e.target.value)};
$('brightness').onchange=e=>{editing=false;change('brightness',e.target.value)};
$('brightness').onblur=$('brightness').onpointercancel=()=>{editing=false};
$('light').onclick=()=>change('brightness',current.brightness?0:lastLight);
$('net').onclick=()=>sync(false);$('sync').onclick=()=>sync(true);sync(false);
let lastPoll=Date.now();setInterval(()=>{
 if(document.hidden)return;updateTime();
 const delay=current.mode==='focus'&&current.focus.status==='running'?900:current.mode==='clock'&&current.focus.status!=='running'?11500:2800;
 if(!pending&&!editing&&Date.now()-lastPoll>=delay){lastPoll=Date.now();schedule(refresh)}
},1000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&!pending)schedule(refresh)});
</script></body></html>)html";
