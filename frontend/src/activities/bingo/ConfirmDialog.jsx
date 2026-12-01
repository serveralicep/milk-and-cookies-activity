import React,{useEffect,useRef,useState} from 'react';
import {createPortal} from 'react-dom';
import './ConfirmDialog.css';
export default function ConfirmDialog({title,description,label='Confirm',onConfirm,onCancel,requireReason=false}){
 const [reason,setReason]=useState('');
 const ref=useRef(null);
 useEffect(()=>{const el=ref.current;el.showModal();return()=>{if(el.open)el.close()}},[]);
 return createPortal(<dialog ref={ref} className="mc-confirm-dialog" aria-labelledby="mc-confirm-title" aria-describedby="mc-confirm-description" onCancel={e=>{e.preventDefault();onCancel()}}><div className="mc-confirm-trim" aria-hidden="true">୨୧ ───── ♡ ───── ୨୧</div><h2 id="mc-confirm-title">{title}</h2><p id="mc-confirm-description">{description}</p>{requireReason&&<label style={{display:"block",textAlign:"left"}}>Reason for revocation<textarea value={reason} maxLength={500} onChange={e=>setReason(e.target.value)} style={{display:"block",width:"100%",boxSizing:"border-box",marginTop:8,font:"inherit"}}/></label>}<div className="mc-confirm-actions"><button autoFocus onClick={onCancel}>Cancel</button><button disabled={requireReason&&!reason.trim()} onClick={()=>onConfirm(reason.trim())}>♡ {label}</button></div><div className="mc-confirm-trim" aria-hidden="true">୨୧ ───── ♡ ───── ୨୧</div></dialog>,document.body);
}
