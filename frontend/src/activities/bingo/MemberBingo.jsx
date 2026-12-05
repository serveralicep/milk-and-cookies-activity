import GenerationAllowance from './GenerationAllowance.jsx';
import ConfirmDialog from './ConfirmDialog.jsx';
import React,{useState,useEffect,useRef} from 'react';
import {apiRequest} from '../../api.js';
import LaceTrim from '../../components/LaceTrim.jsx';
import SatinBow from '../../components/SatinBow.jsx';
import './Bingo.css';
import './MemberBingo.css';
const base='/api/bingo/v2';
const lines=[...Array.from({length:5},(_,i)=>Array.from({length:5},(_,j)=>i*5+j)),...Array.from({length:5},(_,i)=>Array.from({length:5},(_,j)=>j*5+i)),[0,6,12,18,24],[4,8,12,16,20]];
const action=(label,fn,disabled=false)=><button className="bingo-action" disabled={disabled} onClick={fn}>{label}</button>;
export default function MemberBingo({canManage,onStudio}){
 const launchChecked=useRef(false);
 const [collections,setCollections]=useState([]),[id,setId]=useState(''),[error,setError]=useState(''),[loading,setLoading]=useState(true);
 async function load(){setLoading(true);setError('');try{const r=await apiRequest(base+'/collections');let launch=null;if(!launchChecked.current){launchChecked.current=true;try{launch=(await apiRequest(base+'/launch-selection',{method:'POST'})).collection_id}catch{}}setCollections(r.collections);setId(old=>r.collections.some(c=>c.collection_id===launch)?launch:r.collections.some(c=>c.collection_id===old)?old:r.default_collection_id||r.collections[0]?.collection_id||'');}catch(e){setError(e.message)}finally{setLoading(false)}}
 useEffect(()=>{load()},[]);
 const collection=collections.find(c=>c.collection_id===id);
 return <section className="bingo-card member-v2"><LaceTrim/><div className="bingo-content"><header className="bingo-header"><SatinBow width={52}/><p className="bingo-brand">Milk &amp; Cookies</p><h1 className="bingo-title">{collection?.name||'Bingo'}</h1><p className="bingo-subtitle">{collection?.description||'A little collection of challenges'}</p></header>{loading?<p>Opening collections…</p>:error?<div role="alert">{error} {action('Retry',load)}</div>:collection?<Collection key={id} collection={collection} collections={collections} select={setId} canManage={canManage} onStudio={onStudio}/>:<div className="bingo-empty">No published collections yet. {action('Refresh',load)} {canManage&&action('Open Studio',onStudio)}</div>}<footer className="bingo-footer">Good luck, little cookies.</footer></div><LaceTrim inverted/></section>
}

function CurrentChampion({ champion }) {

    if (!champion) return null;

    const assigned = champion.status === 'assigned';
    const unclaimed = champion.status === 'unclaimed';

    return (
        <section
            className="bingo-champion"
            aria-label="Current Champion"
        >

            <span className="champion-crown" aria-hidden="true">
                &#9813;
            </span>

            <h3 className="champion-heading">
                CURRENT CHAMPION
            </h3>

            <div className="champion-avatar">

                <span aria-hidden="true">&#9825;</span>

                {assigned && champion.avatar_url && (
                    <img
                        src={champion.avatar_url}
                        alt=""
                        referrerPolicy="no-referrer"
                        onError={e => {
                            e.currentTarget.style.display = 'none';
                        }}
                    />
                )}

            </div>

            <strong className="champion-name">

                {assigned
                    ? champion.display_name || 'Bingo Champion'
                    : unclaimed
                        ? 'Unclaimed'
                        : 'Updating champion...'}

            </strong>

            <span className="champion-role">

                {assigned
                    ? '? ' + (champion.role_name || 'Bingo Winners') + ' ?'
                    : unclaimed
                        ? '? Awaiting a champion ?'
                        : 'Confirming role ownership'}

            </span>

            <small className="champion-caption">

                {assigned
                    ? 'Until the next champion is crowned'
                    : unclaimed
                        ? 'Will you be the first?'
                        : 'Please check back shortly.'}

            </small>

        </section>
    );
}

function Collection({collection,collections,select,canManage,onStudio}){
 const path=base+'/collections/'+encodeURIComponent(collection.collection_id);
 const [card,setCard]=useState(null),[busy,setBusy]=useState(true),[error,setError]=useState(''),[notice,setNotice]=useState(''),[ready,setReady]=useState(false),[view,setView]=useState('card'),[data,setData]=useState(null),[confirm,setConfirm]=useState(''),[pub,setPub]=useState(null),[now,setNow]=useState(Date.now()),[page,setPage]=useState(0);
 const [allowance,setAllowance]=useState(null);
 const [allowanceError,setAllowanceError]=useState(false);
 const allowanceRevision=useRef(0);
 const allowancePending=useRef(false);
 const lock=useRef(false), current=useRef(true), background=useRef(false), revision=useRef(0);
 const get=route=>apiRequest(path+route), post=(route,body)=>apiRequest(path+route,{method:'POST',body});
 async function refresh(){const r=await get('/card');if(current.current){setCard(r.card);setReady(true)}}

 async function refreshAllowance(force=false){

    if(allowancePending.current && !force)return;

    const version=++allowanceRevision.current;
    allowancePending.current=true;

    try{

        const r=await get('/generation/allowance');

        if(current.current && version===allowanceRevision.current){

            setAllowance({
                ...r.allowance,
                clockOffset:
                    Date.parse(r.allowance.server_time)-Date.now()
            });

            setAllowanceError(false);
        }

    }catch(e){

        if(current.current && version===allowanceRevision.current){

            setAllowanceError(true);
        }

    }finally{

        if(version===allowanceRevision.current){

            allowancePending.current=false;
        }
    }
 }

 async function publicationStatus(){try{const r=await apiRequest(base+'/publication/status');if(current.current)setPub({...r,until:Date.now()+r.retry_after*1000})}catch{if(current.current)setPub(null)}}
 async function run(fn){if(lock.current)return;lock.current=true;revision.current++;setBusy(true);setError('');try{await fn()}catch(e){if(current.current)setError(e.message)}finally{lock.current=false;if(current.current)setBusy(false)}}
 useEffect(()=>{current.current=true;run(async()=>{await refresh();await refreshAllowance(true);await publicationStatus()});return()=>{current.current=false}},[]);
 useEffect(()=>{const t=setInterval(()=>setNow(Date.now()),1000);return()=>clearInterval(t)},[]);
 useEffect(()=>{
   let cancelled=false;
   async function sync(){
     if(cancelled||document.hidden||lock.current||background.current||confirm)return;
     background.current=true;
     const version=revision.current;
     try{
       const r=await get('/'+view);
       if(!cancelled&&current.current&&!lock.current&&version===revision.current){
         if(view==='card'){setCard(r.card);setReady(true)}else setData(r);
       }
     }catch{}finally{background.current=false}
   }
   const tick=()=>sync();
   const t=setInterval(tick,30000);
   const visible=()=>{if(!document.hidden)tick()};
   document.addEventListener('visibilitychange',visible);window.addEventListener('focus',visible);
   return()=>{cancelled=true;clearInterval(t);document.removeEventListener('visibilitychange',visible);window.removeEventListener('focus',visible)};
 },[view,confirm]);
 useEffect(()=>{const t=setInterval(()=>{if(!document.hidden&&!lock.current)publicationStatus()},15000);return()=>clearInterval(t)},[]);

 useEffect(()=>{

    const sync=()=>{

        if(!document.hidden && !lock.current){

            refreshAllowance();
        }
    };

    const timer=setInterval(sync,15000);

    const visible=()=>{

        if(!document.hidden)sync();
    };

    document.addEventListener('visibilitychange',visible);
    window.addEventListener('focus',visible);

    return()=>{

        clearInterval(timer);
        document.removeEventListener('visibilitychange',visible);
        window.removeEventListener('focus',visible);
    };

 },[]);

 const allowanceNow=now+(allowance?.clockOffset||0);

 const resetDue=Boolean(
    allowance?.enabled &&
    allowance.next_reset_at &&
    Date.parse(allowance.next_reset_at)<=allowanceNow
 );

 useEffect(()=>{

    if(resetDue && !lock.current && !document.hidden){

        refreshAllowance();
    }

 },[resetDue]);

 const generationUnavailable=
    !allowance || allowanceError;

 const generationBlocked=
    generationUnavailable ||
    (allowance.enabled && !allowance.can_generate);

 const initialGenerationBlocked=
    generationUnavailable ||
    (
        allowance.enabled &&
        !allowance.first_card_free &&
        !allowance.can_generate
    );

 async function generateInitial(){

    await run(async()=>{

        try{

            const r=await post('/card');
            setCard(r.card);

        }catch(e){

            setReady(false);

            try{await refresh()}catch{}

            throw e;

        }finally{

            await refreshAllowance(true);
        }
    });
 }

 const cooldown=Math.max(0,Math.ceil(((pub?.until||0)-now)/1000));
 const blocked=busy||!!confirm;
 const completed=card?.completed||[];
 const detected=lines.filter(l=>l.every(i=>completed.includes(i)));
 const winning=new Set(detected.flat());
 async function square(i){if(blocked||!ready||!card||card.board[i]===null)return;const old=card;const checked=!completed.includes(i);await run(async()=>{setCard({...old,completed:checked?[...completed,i]:completed.filter(x=>x!==i)});try{const r=await post('/square',{index:i,completed:checked,card_id:old.card_id});setCard(r.card)}catch(e){setCard(old);setReady(false);try{await refresh()}catch{}throw e}})}
 async function open(v){setView(v);setData(null);setPage(0);await run(async()=>{if(v==='card'){await refresh();await refreshAllowance(true);await publicationStatus()}else setData(await get('/'+v))})}
 async function submit(){const kind=confirm;setConfirm('');setNotice('');await run(async()=>{try{if(kind==='publish'){const r=await post('/publish',{card_id:card.card_id});if(!r.published)throw Error('Publication not confirmed. Check before retrying.');setNotice('Your card was published.');if(r.card)setCard(r.card);else{setReady(false);await refresh()}}else if(kind==='verify'){const r=await post('/verification/request',{card_id:card.card_id});setNotice(r.buttons_activated?'Verification request sent.':'Request saved; delivery may need administrator recovery.');await refresh()}else{const r=await post('/card/regenerate',{card_id:card.card_id});setCard(r.card)}}catch(e){setReady(false);try{await refresh()}catch{}throw e}finally{await refreshAllowance(true);await publicationStatus()}})}
 return <><div className="member-toolbar"><label>Collection <select value={collection.collection_id} disabled={blocked} onChange={e=>{if(!lock.current)select(e.target.value)}}>{collections.map(c=><option key={c.collection_id} value={c.collection_id}>{c.name}</option>)}</select></label>{canManage&&action('♡ Studio',onStudio,blocked)}</div><nav className="bingo-actions">{[['card','My Card'],['leaderboard','Leaderboard'],['verifications','Verification History']].map(([v,l])=><button key={v} className="bingo-action" aria-current={view===v?'page':undefined} disabled={blocked} onClick={()=>open(v)}>{l}</button>)}</nav>{error&&<div className="bingo-error" role="alert">{error} {action('Refresh',()=>open(view),blocked)}</div>}{notice&&<p role="status">{notice}</p>}{view==='card'? !card?<div className="bingo-empty">{busy?'Opening your card…':ready?<><GenerationAllowance allowance={allowance} now={allowanceNow} initial={true}/>{generationUnavailable&&<p>Checking generation availability. {action('Retry',()=>refreshAllowance(true),blocked)}</p>}{action('♡ Generate My Card',generateInitial,blocked||initialGenerationBlocked)}</>:action('Retry',()=>open('card'),blocked)}</div>:<div className="bingo-board-layout"><div className="bingo-board-panel"><div className="bingo-letters">{[...'BINGO'].map(l=><span key={l}>{l}</span>)}</div><div className="bingo-grid">{card.board.map((challenge,i)=><button key={i} className={'bingo-square '+(completed.includes(i)?'completed ':'')+(challenge===null?'free-square ':'')+(winning.has(i)?'winning-square':'')} disabled={blocked||!ready||challenge===null} aria-pressed={completed.includes(i)} onClick={()=>square(i)}><span className="square-text">{challenge===null?'FREE':challenge}</span>{completed.includes(i)&&<span className="square-heart">{collection.config?.completion_symbol||'♥'}</span>}</button>)}</div><p className="bingo-save-status">{busy?'Saving / loading…':ready?'Progress saved':'Refresh required'}</p></div><div className="bingo-control-panel"><h2 className="bingo-panel-title">My progress</h2><div className="member-metrics">{[['Squares',completed.length+'/25'],['Detected',detected.length],['Pending',card.pending_count||0],['Verified',card.verified_count||0]].map(([l,v])=><div key={l}><strong>{v}</strong><small>{l}</small></div>)}</div><p className="bingo-subtitle">Only approved lines count toward the leaderboard.</p><GenerationAllowance allowance={allowance} now={allowanceNow}/>{generationUnavailable&&<p>Generation availability unavailable. {action('Retry',()=>refreshAllowance(true),blocked)}</p>}<div className="bingo-actions">{action('New card',()=>setConfirm('regenerate'),blocked||!ready||generationBlocked)}</div><div className="bingo-publication"><h3>Share your card</h3><p>Optional at any stage. Your progress stays private until you publish.</p>{action(cooldown?`Publish in ${cooldown}s`:'♡ Publish My Card',()=>setConfirm('publish'),blocked||!ready||!card.can_publish||!pub?.publication_enabled||pub.publication_pending||cooldown>0)}<small>{!card.can_publish?'Publication unavailable':!pub?'Checking publication availability':pub.publication_pending?'Previous publication awaiting recovery':'60-second cooldown per member'}</small></div><div className="bingo-publication"><h3>Verify your Bingos</h3><p>{card.eligible_count||0} eligible lines. Administrators review a saved snapshot.</p>{action('♡ Request Verification',()=>setConfirm('verify'),blocked||!ready||!card.can_request_verification)}</div>{confirm&&<ConfirmDialog title={confirm==='publish'?'Publish your card?':confirm==='verify'?'Submit for administrator review?':'Replace your current card?'} description={confirm==='regenerate'?'Your current card will be archived. Approved scores remain.':confirm==='publish'?'A snapshot of your current card will be shared in the designated publication channel. Publishing does not award leaderboard points.':'Your card snapshot will be sent to the private review channel.'} label={confirm==='publish'?'Publish Card':confirm==='verify'?'Request Verification':'New Card'} onConfirm={submit} onCancel={()=>setConfirm('')}/>}</div></div>:<div className="member-detail">{busy?'Loading…':!data?'No data loaded.':view==='leaderboard'?<><h2>Leaderboard</h2>
<CurrentChampion champion={data.champion}/>{!data.leaderboard.length?<p>No approved Bingos yet.</p>:data.leaderboard.slice(page*5,page*5+5).map(e=><div className="member-entry" key={e.user_id}><span>#{e.rank} {e.display_name||'Member'} {e.is_you?'(You)':''}</span><strong>{e.verified_lines} {Number(e.verified_lines)===1?'Bingo':'Bingos'}</strong></div>)}{action('Previous',()=>setPage(p=>p-1),page===0)} {action('Next',()=>setPage(p=>p+1),(page+1)*5>=data.leaderboard.length)}</>:<><h2>Verification history</h2>{!data.verifications.length?<p>No requests yet.</p>:data.verifications.map(r=><div className="member-entry" key={r.request_id}><div>{r.display_status} · {r.requested_count} lines<small>{new Date(r.created_at).toLocaleString()}</small>{r.review_note&&<p>{r.review_note}</p>}</div></div>)}</>}</div>}</>
}
