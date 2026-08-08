export type Caption={id:string;start_word_id:number;end_word_id:number;start:number;end:number;source_text:string;display_text:string;text_status:string;template_id:string}
export type Project={revision:number;captions:Caption[];output?:{width?:number;height?:number}}
export type Run={run_id:string;state:'not_ready'|'preparing'|'ready'|'needs_review'|'invalid'|'locked';timeline_ready:boolean;proxy_ready:boolean}
const API=(import.meta.env.VITE_API_URL||'http://127.0.0.1:8766').replace(/\/$/,'')
async function call<T>(path:string,init?:RequestInit):Promise<T>{const response=await fetch(API+path,{headers:{'Content-Type':'application/json'},...init});if(!response.ok){const body=await response.json().catch(()=>({detail:response.statusText}));throw new Error(typeof body.detail==='string'?body.detail:JSON.stringify(body.detail))}return response.json()}
export const api={
  runs:()=>call<Run[]>('/api/runs'),
  prepare:(id:string)=>call<{state:string;word_count:number;caption_count:number;first_mismatch?:unknown}>(`/api/runs/${id}/prepare-timeline`,{method:'POST'}),
  project:(id:string)=>call<{project:Project;word_count:number;media_url:string|null}>(`/api/projects/${id}`),
  timeline:(id:string,start:number,end:number)=>call<{captions:Caption[]}>(`/api/projects/${id}/timeline?start=${start}&end=${end}`),
  command:(id:string,body:Record<string,unknown>)=>call<Project>(`/api/projects/${id}/commands`,{method:'POST',body:JSON.stringify(body)}),
  undo:(id:string)=>call<Project>(`/api/projects/${id}/undo`,{method:'POST'}),
  redo:(id:string)=>call<Project>(`/api/projects/${id}/redo`,{method:'POST'}),
  render:(id:string,start:number,end:number)=>call<{revision:number;media_url:string}>(`/api/projects/${id}/render-preview`,{method:'POST',body:JSON.stringify({start,end})}),
  export:(id:string,revision:number)=>call<{status:string;revision:number;media_url:string}>(`/api/projects/${id}/exports`,{method:'POST',body:JSON.stringify({revision})}),
  media:(path:string)=>API+path,
}

