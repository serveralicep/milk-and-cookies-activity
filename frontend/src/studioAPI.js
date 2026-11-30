import {apiRequest} from './api.js';
const base='/api/bingo/studio';
export const studioAPI={
 access:()=>apiRequest(base+'/access'),
 list:()=>apiRequest(base+'/challenges'),
 add:texts=>apiRequest(base+'/challenges',{method:'POST',body:{challenges:texts.map(text=>({text}))}}),
 edit:(id,text)=>apiRequest(base+'/challenges/'+id,{method:'PUT',body:{text}}),
 remove:id=>apiRequest(base+'/challenges/'+id,{method:'DELETE'}),
 settings:free_space=>apiRequest(base+'/settings',{method:'PUT',body:{free_space}}),
 preview:()=>apiRequest(base+'/preview')
};
