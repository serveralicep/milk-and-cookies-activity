import React,{useEffect,useRef} from 'react';
import {createPortal} from 'react-dom';
import './ConfirmDialog.css';
export default function ConfirmDialog({title,description,label='Confirm',onConfirm,onCancel}){
 const ref=useRef(null);
 useEffect(()=>{const el=ref.current;el.showModal();return()=>{if(el.open)el.close()}},[]);
 return createPortal(<dialog ref={ref} className="mc-confirm-dialog" aria-labelledby="mc-confirm-title" aria-describedby="mc-confirm-description" onCancel={e=>{e.preventDefault();onCancel()}}><div className="mc-confirm-trim" aria-hidden="true">୨୧ ───── ♡ ───── ୨୧</div><h2 id="mc-confirm-title">{title}</h2><p id="mc-confirm-description">{description}</p><div className="mc-confirm-actions"><button autoFocus onClick={onCancel}>Cancel</button><button onClick={onConfirm}>♡ {label}</button></div><div className="mc-confirm-trim" aria-hidden="true">୨୧ ───── ♡ ───── ୨୧</div></dialog>,document.body);
}
