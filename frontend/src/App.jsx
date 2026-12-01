import StudioV2 from './activities/bingo/StudioV2.jsx';
import MemberBingo from './activities/bingo/MemberBingo.jsx';
import React, {useState,useEffect} from 'react';
import Bingo from './activities/bingo/Bingo.jsx';
import Leaderboard from './activities/bingo/Leaderboard.jsx';
import Studio from './activities/bingo/Studio.jsx';
import {studioAPI} from './studioAPI.js';
import {apiRequest} from './api.js';
export default function App(){
 const [screen,setScreen]=useState('bingo');
 const [canManage,setCanManage]=useState(false);
 useEffect(()=>{let active=true; (import.meta.env.VITE_BINGO_V2_ENABLED === "true" ? apiRequest("/api/bingo/v2/studio/access") : studioAPI.access()).then(r=>{if(active)setCanManage(r.is_admin===true)}).catch(()=>{if(active)setCanManage(false)}); return ()=>{active=false}},[]);
 return <main className="activity-app">{import.meta.env.VITE_BINGO_V2_ENABLED === "true" && screen !== "studio" ? <MemberBingo canManage={canManage} onStudio={()=>setScreen("studio")}/> : <>{screen==='leaderboard'?<Leaderboard onBack={()=>setScreen('bingo')}/>:screen==='studio'&&canManage?(import.meta.env.VITE_BINGO_V2_ENABLED === "true" ? <StudioV2 onBack={()=>setScreen('bingo')}/> : <Studio onBack={()=>setScreen('bingo')}/>):<Bingo canManage={canManage} onStudio={()=>setScreen('studio')} onLeaderboard={()=>setScreen('leaderboard')}/>}</>}</main>;
}
