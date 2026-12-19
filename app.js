'use strict';
const $ = id => document.getElementById(id);
const glyphs = {
  discover:'<circle cx="12" cy="12" r="9.5"/><path d="m16.5 7.5-2.8 6.2-6.2 2.8 2.8-6.2z"/>',
  calendar:'<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M7.8 2.8v4.4M16.2 2.8v4.4M3 10.2h18"/>',
  bookmark:'<path d="M6 4.5a1.7 1.7 0 0 1 1.7-1.7h8.6A1.7 1.7 0 0 1 18 4.5V21l-6-4.2L6 21z"/>',
  world:'<circle cx="12" cy="12" r="9.5"/><ellipse cx="12" cy="12" rx="4.2" ry="9.5"/><path d="M2.5 12h19"/>',
  search:'<circle cx="10.5" cy="10.5" r="7.3"/><path d="m16 16 5 5"/>',
  down:'<path d="m6 9 6 6 6-6"/>',prev:'<path d="m15 6-6 6 6 6"/>',next:'<path d="m9 6 6 6-6 6"/>',
  category:'<path d="M3 7.8 12 3l9 4.8-9 4.7zM3 12l9 4.7 9-4.7M3 16.4l9 4.6 9-4.6"/>',
  ticket:'<path d="M3 5h18v5a2 2 0 0 0 0 4v5H3v-5a2 2 0 1 0 0-4zM15.5 6v2m0 3v2m0 3v2"/>',
  grid:'<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  list:'<path d="M8 5.5h13M8 12h13M8 18.5h13M3 5.5h.5M3 12h.5M3 18.5h.5"/>',
  pin:'<path d="M20 10c0 5.3-8 12-8 12S4 15.3 4 10a8 8 0 1 1 16 0z"/><circle cx="12" cy="10" r="2.8"/>',
  clock:'<circle cx="12" cy="12" r="9.5"/><path d="M12 6.5V12l4 2"/>',
  all:'<path d="M2 21h20M4 21V8h6v13m0-17 7-2v19m0-10h4v10M7 12v.1M7 16v.1m6.5-9v.1m0 4v.1m0 4v.1"/>',
  sz:'<path d="M2 21h20M4 21V10l5-3v14m1.5 0 .9-14L14 2l2.3 5 .7 14m1-9 2-2v11M6.5 13v.3m0 3v.3"/>',
  hk:'<path d="M2 21h20M4 21V7l5-3v17M4 7l5 7-5 7M12 21V6l3-3 3 3v15M15 6v15m3-10 3 2v8M4 4V2"/>',
  x:'<path d="m6 6 12 12M18 6 6 18"/>',
  info:'<circle cx="12" cy="12" r="9.5"/><path d="M12 11v5m0-9v.4"/>',
  people:'<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c0-4 2-6 6.5-6s6.5 2 6.5 6M16 5q5 3 0 6m1 3c3 .2 4.5 2 4.5 5"/>',
  add:'<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M8 3v4m8-4v4M3 10h18m-9 3v5m-2.5-2.5h5"/>'
};
const icon = name => `<svg aria-hidden="true" viewBox="0 0 24 24">${glyphs[name]}</svg>`;
const esc = v => String(v ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function get(key, fallback) { try {return JSON.parse(localStorage.getItem('bayline.'+key)) ?? fallback;} catch {return fallback;} }
function put(key, value) { try {localStorage.setItem('bayline.'+key,JSON.stringify(value));return true;} catch {return false;} }
const offset = 8 * 3600000;
const dateKey = (n=Date.now()) => new Date(n+offset).toISOString().slice(0,10);
const shift = (d,n) => new Date(Date.parse(d.slice(0,10)) + n*86400000).toISOString().slice(0,10);
const asDay = x => x.slice(0,10);
const clock = x => x.slice(11,16);
const lastDay = e => asDay(e.end || e.start);
let zh = !!get('zh',false), data, selected, flashTimer;
const t = (en,cn) => zh ? cn : en;
const cityName = id => ({all:t('All cities','全部城市'),sz:t('Shenzhen','深圳'),hk:t('Hong Kong','香港')})[id];
const types = {Conference:'会议',Meetup:'聚会',Workshop:'工作坊',Talk:'讲座',Hackathon:'黑客松',Expo:'展会',Performance:'演出'};
const typeName = k => (zh && types[k]) || k;
const label = e => zh && e.titleZh || e.title;
const venue = e => (zh && e.venueZh || e.venue) || t('Check with organizer','请向主办方确认');
const fee = e => !e.fee?'': e.fee==='Free'?t('Free','免费'):e.fee==='See options'?t('Ticket options','多种票价'):e.fee.replace(/^From /,t('From ','起价 '));
const sourceName = id => ({'yat-hk':"Yat’s List (yatslist.com)",'yat-sz':"Yat’s List (yatslist.com)",hkstp:'HKSTP',hkust:'HKUST CSE',assistant:'Shenzhen Assistant',gm:'GMAsia',organizer:t('Event organizer','主办方')})[id];
const sourcePages = {'yat-sz':'https://yatslist.com/szevents/','yat-hk':'https://yatslist.com/hkevents/',assistant:'https://shenzhenassistant.com/events',gm:'https://gmasia.ai/events/hong-kong',hkstp:'https://aiforall.hkstp.org/',hkust:'https://cse.hkust.edu.hk/pg/seminars/'};
const saved = new Set(get('saved',[]));
const base = () => ({city:'all',date:'all',type:'all',price:'all',q:'',day:'',month:dateKey().slice(0,7),limit:12});
const state = {page:'discover',view:get('view','grid'),...base()};
const fmt = (d,spec) => new Intl.DateTimeFormat(zh?'zh-CN':'en-US',{timeZone:'UTC',...spec}).format(new Date(asDay(d)+'T00:00:00Z'));
const dayText = d => fmt(d,{month:'short',day:'numeric'});
const validLink = u => {try{return ['http:','https:'].includes(new URL(u).protocol);}catch{return false;}};
function external(url,title,cls=''){
  if (!validLink(url)) return '';
  return `<a href="${esc(url)}" class="${cls}" target="_blank" rel="noopener noreferrer">${esc(title)}</a>`;
}
function over(e){
  const stop=e.end || e.start;
  return stop.length===10 ? stop<dateKey() : Date.parse(stop)<=Date.now();
}
function started(e){return e.start.length>10?Date.parse(e.start)<=Date.now():e.start<dateKey();}
function stamp(e,detail=false){
  let multi=asDay(e.start)!==lastDay(e);
  let begin=detail?fmt(e.start,{month:'short',day:'numeric',weekday:'short',year:'numeric'}):fmt(e.start,{weekday:'short'});
  if (multi) begin=dayText(e.start)+' – '+dayText(e.end)+(detail?' '+lastDay(e).slice(0,4):'');
  let when=e.start.length===10?t('Time TBA','时间待定'):clock(e.start)+(e.end?.length>10&&!multi?' – '+clock(e.end):'');
  if (detail && multi && e.start.length>10) return `${dayText(e.start)} ${clock(e.start)} – ${dayText(e.end)} ${clock(e.end)} (UTC+8)`;
  return begin+' · '+when+(detail?' (UTC+8)':'');
}
function toast(message){
  $('toast').textContent=message;
  $('toast').classList.add('on');
  clearTimeout(flashTimer);
  flashTimer=setTimeout(()=>$('toast').classList.remove('on'),2400);
}
function navigation(){
  const num=data.events.filter(e=>!over(e)&&saved.has(e.id)).length;
  $('nav').innerHTML=[['discover','discover',t('Discover','发现')],['calendar','calendar',t('Calendar','日历')],['saved','bookmark',t('Saved','收藏')]]
    .map(([key,sym,name])=>`<button data-page="${key}" ${key===state.page?'aria-current="page"':''}>${icon(sym)}${name}${key==='saved'&&num?`<b>${num}</b>`:''}</button>`).join('');
  const fresh=asDay(data.updated)===dateKey();
  const recent=fresh?t('today','今天'):dayText(data.updated);
  const incomplete=Object.values(data.sources).some(s=>!s.ok);
  $('fresh').classList.toggle('warn',incomplete||!fresh);
  $('fresh').innerHTML=`<span>${t('Updated ','更新于 ')}${recent}<span class="stamp">${fresh?' · '+clock(data.updated):''}</span></span>`;
  $('fresh').title=t('Update history and event sources','更新与活动来源');
  $('lang').innerHTML=icon('world')+t('中文','EN');
  $('lang').ariaLabel=t('切换至中文','Switch to English');
  document.documentElement.lang=t('en','zh');
  $('heading').textContent=t('AI Events','AI 活动');
  $('sub').textContent=t('Shenzhen & Hong Kong','深圳与香港');
  $('glass').innerHTML=icon('search');
  $('search').placeholder=t('Search events, topics, or venues','搜索活动、主题或地点');
  $('search').ariaLabel=$('search').placeholder;
  $('foot').innerHTML=`<span>${t('All times are local (UTC+8).','所有时间均为当地时间（UTC+8）。')} · ${t('Listings include','部分活动来自')} ${external('https://yatslist.com/',"Yat’s List (yatslist.com)")}</span><button data-info>${icon('info')}${t('Sources & updates','来源与更新')}</button>`;
}
function select(key,sym,options){
  const current=options.find(o=>o[0]===state[key])||options[0];
  return `<label class="select ${state[key]==='all'?'':'chosen'}">${icon(sym)}<span>${esc(current[1])}</span>${icon('down')}<select id="filter-${key}" aria-label="${options[0][1]}" data-filter="${key}">${options.map(([value,txt])=>`<option value="${esc(value)}" ${current[0]===value?'selected':''}>${esc(txt)}</option>`).join('')}</select></label>`;
}
function controls(){
  $('cities').innerHTML=['all','sz','hk'].map(key=>`<button data-city="${key}" aria-pressed="${state.city===key}">${icon(key)}${cityName(key)}</button>`).join('');
  const ds=[['all',t('All dates','全部日期')],['today',t('Today','今天')],['tomorrow',t('Tomorrow','明天')],['weekend',t('This weekend','本周末')],['week',t('Next 7 days','未来7天')],['month',t('Next 30 days','未来30天')]];
  const ts=[['all',t('Event type','活动类型')],...Object.keys(types).filter(k=>data.events.some(e=>e.type===k&&!over(e))).map(k=>[k,typeName(k)])];
  const ps=[['all',t('Any price','全部票价')],['free',t('Free','免费')],['paid',t('Paid','付费')]];
  $('filters').innerHTML=(state.page==='calendar'?'':select('date','calendar',ds))+select('type','category',ts)+select('price','ticket',ps);
  $('view').innerHTML=['grid','list'].map(k=>`<button data-view="${k}" aria-pressed="${state.view===k}" aria-label="${k==='grid'?t('Grid view','网格视图'):t('List view','列表视图')}">${icon(k)}</button>`).join('');
  $('search').value=state.q;
}
function filtersApply(e) {
  if (over(e) || (state.page==='saved' && !saved.has(e.id))) return false;
  if (state.city!=='all' && state.city!==e.city || state.type!=='all' && state.type!==e.type) return false;
  if (state.price==='free' && e.fee!=='Free' || state.price==='paid' && (!e.fee || ['Free','See options'].includes(e.fee) || /(?:^|[¥$ ])0(?:\D|$)/.test(e.fee))) return false;
  const d=dateKey(), start=asDay(e.start), end=lastDay(e);
  const dow=(new Date(d).getUTCDay()+6)%7;
  let a=d,b='9999-12-31';
  if (state.date==='tomorrow') a=b=shift(d,1);
  if (state.date==='today') b=d;
  if (state.date==='weekend') {a=shift(d,Math.max(0,5-dow));b=shift(d,6-dow);}
  if (state.date==='week') b=shift(d,6);
  if (state.date==='month') b=shift(d,29);
  if(start>b || end<a) return false;
  if (state.q.trim()){
    const hay=[e.title,e.titleZh,e.venue,e.venueZh,e.host,e.type,e.summary,cityName(e.city),e.city==='hk'?'Hong Kong 香港':'Shenzhen 深圳',typeName(e.type)].join(' ').toLowerCase();
    return state.q.trim().toLowerCase().split(/\s+/).every(word=>hay.includes(word));
  }
  return true;
}
function calendar(events){
  let first=state.month+'-01', n=new Date(Date.parse(first)).getUTCDay();
  const title=fmt(first,{month:'long',year:'numeric'});
  const canBack=state.month>dateKey().slice(0,7);
  const pos=new Date(first),next=new Date(Date.UTC(pos.getUTCFullYear(),pos.getUTCMonth()+1,1)).toISOString().slice(0,10);
  let cal=`<div class="month"><h2>${title}</h2><div class="months"><button data-month="-1" aria-label="${t('Previous month','上月')}" ${!canBack?'disabled':''}>${icon('prev')}</button><button data-month="0">${t('Today','今天')}</button><button data-month="1" aria-label="${t('Next month','下月')}">${icon('next')}</button></div></div><div class="dates">`;
  const weekdays=t(['Sun','Mon','Tue','Wed','Thu','Fri','Sat'],['日','一','二','三','四','五','六']);
  cal+=weekdays.map(w=>`<span>${w}</span>`).join('')+'<div class="blank"></div>'.repeat(n);
  let day=first;
  for(;day<next;day=shift(day,1)){
    const on=day<dateKey()?[]:events.filter(e=>asDay(e.start)<=day&&lastDay(e)>=day);
    const dots=['sz','hk'].map(c=>on.some(e=>e.city===c)?`<i class="${c}"></i>`:'').join('');
    cal+=`<button class="${day===dateKey()?'now':''}" aria-label="${dayText(day)} · ${on.length} ${t('events','场')}" data-day="${day}" aria-pressed="${state.day===day}" ${day<dateKey()?'disabled':''}>${Number(day.slice(8))}<small>${dots}${on.length||''}</small></button>`;
  }
  cal+='<div class="blank"></div>'.repeat((7-new Date(next).getUTCDay())%7)+'</div>';
  $('calendar').innerHTML=cal;
  return events.filter(e=>state.day ? asDay(e.start)<=state.day && lastDay(e)>=state.day : asDay(e.start)<next && lastDay(e)>=first);
}
function coverIndex(e,recent=[]){
  const title=e.title.toLowerCase();
  const explicit={'45w87n':0,'4xpjt7':1,'drmudu':8,'3mvk09':2,'cjb5qw':9,'bvglgj':4,'deqe0s':17,'d5v0ih':3,'r0ptmf':14};
  if(e.ref in explicit) return explicit[e.ref];
  const genre={Conference:[8,5,0,16,15],Workshop:[3,4,7,12,9],Talk:[0,13,8,15,11],Expo:[14,8,5,16],Performance:[5,8,17],Hackathon:[12,3,9,15],Meetup:[10,3,16,7,11]};
  let choices=genre[e.type]||[0,11,15,7];
  if(/robot|embodied/.test(title)) choices=[2,14,6,9];
  else if(/coffee|café|cowork/.test(title)) choices=[10,3,16];
  else if(/chip|semiconductor|hardware/.test(title)) choices=[9,14,2,6];
  else if(/video|film|animation|creator|media/.test(title)) choices=[17,1,4,11];
  else if(/code|coding|software|programming/.test(title)) choices=[12,3,15,9];
  else if(/agent|research|optimization|model|intelligence/.test(title)) choices=[13,0,15,6,4];
  const clean=choices.filter(k=>!recent.slice(-5).includes(k));
  return clean.length?clean[0]:choices[parseInt(e.id.slice(-3),16)%choices.length];
}
function art(n,inner=''){
  const x=[.6,50,99.4][n%3],y=[1,50,99][Math.floor(n%9/3)];
  return `<div class="art" aria-hidden="true"><div class="poster ${n>8?'b':''}" style="--x:${x}%;--y:${y}%"></div>${inner}</div>`;
}
function meta(e){
  return `<div class="meta"><span class="city ${e.city}">${cityName(e.city)}</span><span class="genre">${esc(typeName(e.type))}</span><span class="price ${e.fee==='Free'?'free':''}">${esc(fee(e))}</span></div>`;
}
function saveButton(e,detail=false){
  const active=saved.has(e.id);
  const name=active?t('Remove from saved','取消收藏'):t('Save event','收藏活动');
  return `<button class="${detail?'action'+(active?' saved':''):'book'}" data-save="${e.id}" aria-label="${name} · ${esc(label(e))}" title="${name}" aria-pressed="${active}">${icon('bookmark')}${detail?(active?t('Saved','已收藏'):t('Save','收藏')):''}</button>`;
}
function card(e,cover){
  const date=`<div class="date"><b>${fmt(e.start,{month:'short'})}</b><strong>${Number(e.start.slice(8,10))}</strong></div>`;
  return `<article class="card">${art(cover,date)}<div class="body">${meta(e)}<h3>${esc(label(e))}</h3>
    <div class="time">${icon('clock')}${started(e)?t('In progress · ','进行中 · '):''}${stamp(e)}</div>
    <div class="place">${icon('pin')}<span>${esc(venue(e))}</span></div></div>
    <button class="open" data-id="${e.id}" data-cover="${cover}" aria-haspopup="dialog" aria-label="${esc(label(e)+' · '+dayText(e.start)+' · '+cityName(e.city))}"></button>${saveButton(e)}</article>`;
}
function output(){
  let events=data.events.filter(filtersApply);
  const cal=state.page==='calendar',bookmarks=state.page==='saved';
  const filtered=state.q.trim()||state.city!=='all'||state.type!=='all'||state.date!=='all'||state.price!=='all'||state.day;
  $('notice').innerHTML=filtered?`<span>${t('Times shown in UTC+8','时间为 UTC+8')}</span><button class="reset" data-reset>${icon('x')}${t('Clear filters','清除筛选')}</button>`:'';
  if(cal) events=calendar(events);
  else $('calendar').innerHTML='';
  // Show upcoming starts first. Events in progress are available under Today and in Calendar.
  if(!cal && !bookmarks && state.date==='all' && !state.q.trim()) events=events.filter(e=>!started(e));
  let title=cal?(state.day?dayText(state.day):fmt(state.month+'-01',{month:'long'}))+t(' events','活动'):bookmarks?t('Saved events','收藏的活动'):state.q.trim()?t('Search results','搜索结果'):state.date==='today'?t('Today’s events','今日活动'):t('Upcoming events','即将举行');
  $('results').innerHTML=esc(title)+`<small>${events.length}</small>`;
  $('cards').className=state.view==='list'?'list':'';
  const covers=[];
  $('cards').innerHTML=events.slice(0,state.limit).map(e=>{
    const n=coverIndex(e,covers);covers.push(n);return card(e,n);
  }).join('');
  if(!events.length){
    const emptySaved=bookmarks&&!filtered;
    const message=emptySaved?t('No saved events yet','还没有收藏活动'):t('No matching events','没有符合条件的活动');
    const advice=emptySaved?t('Use the bookmark on an event to save it on this device.','点击活动上的收藏按钮，即可在此设备上保存。'):t('Try another date or change your filters.','请尝试更换日期或筛选条件。');
    $('cards').innerHTML=`<div class="empty">${icon(emptySaved?'bookmark':'search')}<h3>${message}</h3><p>${advice}</p><button class="primary" ${filtered?'data-reset':'data-page="discover"'}>${filtered?t('Clear filters','清除筛选'):t('Discover events','发现活动')}</button></div>`;
  }
  $('more').innerHTML=events.length>state.limit?`<button class="load" data-more>${t('Show more events','加载更多活动')}${icon('down')}</button>`:'';
}
function render(){navigation();controls();output();}
function show(content){
  $('modal').innerHTML=`<button class="close" aria-label="${t('Close','关闭')}" data-close>${icon('x')}</button>`+content;
  if(!$('modal').open) $('modal').showModal();
  $('modal').scrollTop=0;
}
function details(e,n){
  selected={event:e,n};
  const link=e.sourceUrl || e.url;
  const backup=data.sources[e.feed]?.ok===false;
  const item=(sym,txt)=>`<div class="info">${icon(sym)}<span>${esc(txt)}</span></div>`;
  show(art(n)+`<div class="detail">${meta(e)}<h2 id="detailTitle">${esc(label(e))}</h2>
    ${item('calendar',stamp(e,true))}${item('pin',venue(e)+' · '+cityName(e.city))}${e.host?item('people',e.host):''}
    ${e.summary?`<p>${esc(e.summary)}</p>`:''}
    ${!zh&&e.titleZh&&e.titleZh!==e.title?`<p class="hint">${esc(e.titleZh)}</p>`:''}
    ${zh&&e.feeZh?`<p class="hint">${esc(e.feeZh)}</p>`:''}
    <div class="source">${t('Source','来源')} · ${external(link,sourceName(e.feed))}${backup?' · '+t('Cached listing','缓存数据'):''}</div>
    <div class="actions">
    ${external(e.url||link,e.url&&e.sourceUrl?t('Registration','报名信息'):t('Event website','活动官网'),'action primary')}
    <button class="action" data-ics>${icon('add')}${t('Add to calendar','添加到日历')}</button>${saveButton(e,true)}</div>
    <p class="hint">${t('Confirm admission, price and venue with the organizer before you go.','请在出发前向主办方确认入场资格、票价和地点。')}</p></div>`);
}
function sources(){
  selected=null;
  const list=Object.entries(sourcePages).map(([key,url])=>{
    const s=data.sources[key],city=key.startsWith('yat-')?' · '+cityName(key.slice(-2)):'';
    const time=s?.checked?dayText(s.checked)+' · '+clock(s.checked):t('No data','暂无数据');
    return `<div class="row">${external(url,sourceName(key)+city)}<small>${!s?.ok?t('Unavailable · ','暂不可用 · '):''}${time}</small></div>`;
  }).join('');
  show(`<div class="detail"><h2 id="detailTitle">${t('Sources & updates','来源与更新')}</h2>
    <p>${t('The daily check is scheduled for 08:47 local time (UTC+8). These are the last successful checks for each source.','每日计划于当地时间 08:47（UTC+8）更新。下方显示各来源上次成功获取数据的时间。')}</p>
    ${list}
    <p class="hint">${t('Includes selected organizer announcements. A feed outage may leave listings up to seven days old. Discover shows upcoming starts. Choose Today to include events in progress.','另收录部分主办方公告。部分来源中断时最多保留七天的缓存。选择今天可查看进行中的活动。')}</p>
    <p class="hint">${t('Cover images are illustrations. Bookmarks are stored only in this browser.','封面为示意图。收藏仅保存在当前浏览器。')}</p></div>`);
}
// Fold iCalendar lines by UTF-8 octet count without splitting multibyte characters.
function calendarFile(e) {
  const clean=s=>String(s).replace(/\\/g,'\\\\').replace(/\r?\n/g,'\\n').replace(/[,;]/g,'\\$&');
  const utc=d=>new Date(d).toISOString().replace(/[-:]/g,'').replace(/\.\d+Z/,'Z');
  const fold=line=>{
    const encoder=new TextEncoder();let result='',size=0;
    for (const ch of line){const n=encoder.encode(ch).length;if(size+n>75){result+='\r\n ';size=1;} result+=ch;size+=n;}
    return result;
  };
  const lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Bayline//AI Events//EN','CALSCALE:GREGORIAN','BEGIN:VEVENT','UID:'+e.id+'@bayline.events','DTSTAMP:'+utc(Date.now())];
  if(e.start.length===10){
    lines.push('DTSTART;VALUE=DATE:'+e.start.replaceAll('-',''),'DTEND;VALUE=DATE:'+shift(lastDay(e),1).replaceAll('-',''));
  } else {
    lines.push('DTSTART:'+utc(e.start));
    if(e.end) lines.push('DTEND:'+utc(e.end));
  }
  lines.push('SUMMARY:'+clean(label(e)),'LOCATION:'+clean(venue(e)+', '+cityName(e.city)),'DESCRIPTION:'+clean((e.summary||'')+'\n'+sourceName(e.feed)+' '+(e.sourceUrl||e.url)),'URL:'+(e.sourceUrl||e.url),'END:VEVENT','END:VCALENDAR');
  return lines.map(fold).join('\r\n')+'\r\n';
}
function save(e){
  const add=!saved.has(e.id);
  if(add) saved.add(e.id); else saved.delete(e.id);
  const stored=put('saved',[...saved]);
  navigation();
  if(state.page==='saved'&&!add) output();
  else {
    const b=$('cards').querySelector('[data-save="'+e.id+'"]');
    if(b){const focus=document.activeElement===b;b.outerHTML=saveButton(e);if(focus)$('cards').querySelector('[data-save="'+e.id+'"]').focus({preventScroll:true});}
  }
  if($('modal').open){
    const b=$('modal').querySelector('[data-save]');
    if(b){b.outerHTML=saveButton(e,true);$('modal').querySelector('[data-save]').focus({preventScroll:true});}
  }else toast(!stored?t('Saved only for this session','仅在本次会话生效'):add?t('Event saved','已收藏'):t('Removed from saved','已移除收藏'));
}
function reset(){
  Object.assign(state,base());
  render();
}
document.addEventListener('click',ev=>{
  const el=ev.target.closest('button, #home');
  if(ev.target===$('modal')&&!ev.target.closest('.detail')){
    const r=$('modal').getBoundingClientRect();
    if(ev.clientX<r.left||ev.clientX>r.right||ev.clientY<r.top||ev.clientY>r.bottom)$('modal').close();
  }
  if(!el)return;
  if('retry' in el.dataset){loadData();return;}
  if(!data)return;
  const a=el.dataset;
  if(el.id==='home'||a.page){
    ev.preventDefault();state.page=a.page||'discover';reset();window.scrollTo(0,0);
  }else if(el.id==='lang'){zh=!zh;put('zh',zh);render();}
  else if(el.id==='fresh'||'info' in a)sources();
  else if('close' in a)$('modal').close();
  else if('reset' in a)reset();
  else if(a.city){state.city=a.city;state.limit=12;controls();output();}
  else if(a.view){state.view=a.view;put('view',state.view);controls();output();}
  else if(a.save){const e=data.events.find(e=>e.id===a.save)||selected?.event;if(e)save(e);}
  else if(a.id)details(data.events.find(e=>e.id===a.id),+a.cover);
  else if('more' in a){state.limit+=12;output();}
  else if(a.day){state.day=state.day===a.day?'':a.day;state.limit=12;output();$('results').scrollIntoView({block:'nearest'});}
  else if('month' in a){
    const date=new Date(state.month+'-01');
    date.setUTCMonth(date.getUTCMonth()+Number(a.month));
    state.month=a.month==='0'?dateKey().slice(0,7):date.toISOString().slice(0,7);
    state.day=a.month==='0'?dateKey():'';state.limit=12;output();
  }else if('ics' in a){
    const blob=new Blob([calendarFile(selected.event)],{type:'text/calendar;charset=utf-8'});
    const link=document.createElement('a');link.href=URL.createObjectURL(blob);link.download='Bayline-'+selected.event.id+'.ics';document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(link.href),30000);
  }
});
$('filters').addEventListener('change',ev=>{
  const k=ev.target.dataset.filter;
  if(k){state[k]=ev.target.value;state.limit=12;controls();output();$('filter-'+k).focus({preventScroll:true});}
});
$('search').addEventListener('input',ev=>{state.q=ev.target.value;state.limit=12;if(data)output();});
document.addEventListener('keydown',ev=>{
  if(ev.key==='/'&&!ev.ctrlKey&&!ev.metaKey&&!$('modal').open&&document.activeElement!==$('search')){ev.preventDefault();$('search').focus();}
});
async function loadData(){
  try{
    let next=window.BAYLINE_SNAPSHOT;
    if(!next){
      const res=await fetch('events.json',{cache:'no-cache'});
      if(!res.ok)throw Error('Unavailable');
      next=await res.json();
    }
    if(!next?.events?.length||!next.updated)throw Error('No data');
    if(next.updated!==data?.updated){data=next;render();}
    else if(!$('modal').open){navigation();output();}
  }catch(error){
    if(!data) $('cards').innerHTML='<div class="empty"><p>Unable to load the listings.</p><button data-retry>Try again</button></div>';
  }
}
loadData();
setInterval(()=>{if(!document.hidden)loadData();},15*60*1000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)loadData();});
