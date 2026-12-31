class SaltzerStory extends HTMLElement {
 connectedCallback(){
  if(this.shadowRoot)return;
  const root=this.attachShadow({mode:'open'});
  root.innerHTML=`<style>
 :host{display:block;min-width:0;width:100%;container-type:inline-size}
 *{box-sizing:border-box}
 section{background:radial-gradient(ellipse at 100% 0,#29474e,transparent 65%),#101e26;color:#f7f5ed;border-radius:24px;padding:clamp(18px,5cqw,48px);font:16px/1.45 system-ui;text-align:left}
 header,nav,footer{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
 header,small{font:12px/1.6 monospace;letter-spacing:.06em;color:#99e7cd}
 i{display:inline-block;vertical-align:middle;width:28px;height:18px;background:repeating-linear-gradient(90deg,#99e7cd 0 5px,transparent 5px 9px);transform:skew(-24deg);margin-right:10px}
 button{cursor:pointer;color:inherit;font:inherit;font-size:14px;padding:10px 13px;background:transparent;border:1px solid #70858d;border-radius:24px}
 button[aria-pressed=true],button:hover{background:#a7eed5;color:#11232b}
 nav{justify-content:flex-start;margin:24px 0}
 h2{font:normal clamp(24px,5.4cqw,44px)/1.1 Georgia;margin:10px 0}
 p{margin:12px 0 20px;color:#c3d2d7;max-width:60ch}
 main{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:24px 0}
 article{position:relative;padding:19px 15px;background:#ffffff0a;border:1px solid #ffffff24;border-radius:15px;font-size:15px;overflow:hidden}
 b{display:block;margin-bottom:8px;font-weight:500;font-size:13px;color:#ffcb92}
 article:after{content:'';position:absolute;bottom:0;left:0;height:3px;width:100%;background:#94e8c8;transform-origin:left}
 .go article{animation:rise .46s ease-out calc(var(--n)*440ms) backwards}
 .go article:after{animation:flow .55s ease-in-out calc(var(--n)*440ms) backwards}
 .go div{animation:rise .38s ease-out}
 @keyframes rise{from{opacity:0;transform:translateY(12px)}}
 @keyframes flow{from{transform:scaleX(0)}}
 @container(max-width:560px){main{grid-template-columns:1fr;gap:8px}article{padding:12px}nav{gap:5px}button{padding:10px 9px;font-size:13px}}
 @media(prefers-reduced-motion:reduce){*,:after{animation:none!important}}
 </style><section><header><span><i></i>SALTZER</span>REVIEW ROOM</header>
 <nav aria-label="Choose a sample request"><button>Freight</button><button>Refunds</button><button>Deploys</button></nav>
 <div aria-live="polite"></div><footer><small>FICTIONAL CASE · LOCAL REGISTER</small><button>Replay ↻</button></footer></section>`;
  const cases=[
   ['WT-2048','Would you stop this truck?','The seal on a Newark shipment differs from the bill of lading.','An agent asks to hold the load.','Dispatch checks the mismatch and approves.','The load is held. A retry returns the same decision.'],
   ['RF-812','Who can approve $840?','A customer reports a duplicate charge. The review limit is $500.','Support proposes an $840 refund.','The regular reviewer lacks authority. A supervisor approves.','Authorization is recorded once. No money moves.'],
   ['DP-42','Can checkout ship tonight?','Version 2.8 passed its checks. Two requests are waiting for the same production release.','An agent proposes the release twice under separate keys.','A supervisor approves the first request.','The second request goes stale. No code ships from this demo.']
  ];
  const panel=root.querySelector('section'),buttons=[...root.querySelectorAll('nav button')];
  function show(i,play=true){
   const [ref,title,desc,...steps]=cases[i];
   buttons.forEach((b,j)=>b.setAttribute('aria-pressed',String(i===j)));
   root.querySelector('div').innerHTML='<small>'+ref+'</small><h2>'+title+'</h2><p>'+desc+'</p><main>'+steps.map((s,j)=>'<article style="--n:'+j+'"><b>'+['01 / Request','02 / Review','03 / Record'][j]+'</b>'+s+'</article>').join('')+'</main>';
   if(play)panel.classList.add('go');
   root.querySelector('footer button').onclick=()=>show(i);
  }
  buttons.forEach((b,i)=>b.onclick=()=>show(i));
  show(0,false);
  if(window.IntersectionObserver)new IntersectionObserver(([entry],observer)=>{
    if(entry.isIntersecting){panel.classList.add('go');observer.disconnect()}
  },{threshold:.15}).observe(panel);
 }
}
customElements.define('saltzer-story',SaltzerStory);
