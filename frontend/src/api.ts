const BASE=(import.meta.env.VITE_API_BASE_URL || '/api/v1').trim().replace(/\/$/,'')
if(import.meta.env.PROD&&/^(?:(?:https?:)?\/\/)?(?:localhost|127(?:\.\d{1,3}){3}|\[::1\])(?::\d+)?(?:\/|$)/i.test(BASE))throw new Error('Production API configuration cannot point to localhost')
let accessToken:string|null=null
let tokenVersion=0
let refreshFlight:Promise<any|null>|null=null
export function setToken(token:string|null){accessToken=token;tokenVersion+=1}
async function send(path:string,init:RequestInit={},withAuth=true):Promise<Response>{
 const headers=new Headers(init.headers)
 if(!(init.body instanceof FormData)&&!headers.has('Content-Type'))headers.set('Content-Type','application/json')
 if(withAuth&&accessToken)headers.set('Authorization','Bearer '+accessToken)
 return fetch(BASE+path,{...init,credentials:'include',headers})
}
async function parse<T>(response:Response):Promise<T>{
 if(!response.ok){const body=await response.json().catch(()=>({}));const detail=body.detail;const message=Array.isArray(detail)?detail.map((item:any)=>item.msg).filter(Boolean).join('; '):typeof detail==='string'?detail:'Something went wrong. Please try again.';throw new Error(message||'Something went wrong. Please try again.')}
 return response.status===204?undefined as T:response.json()
}
/** One shared refresh attempt; returns null for an anonymous or expired session. */
export function restoreSession():Promise<any|null>{
 if(refreshFlight)return refreshFlight
 const versionAtStart=tokenVersion
 const request=(async()=>{
  try{
   const response=await send('/auth/refresh',{method:'POST'},false)
   if(!response.ok){if(tokenVersion===versionAtStart)setToken(null);return null}
   const result=await response.json()
   if(tokenVersion!==versionAtStart)return null
   setToken(result.access_token)
   return result
  }catch{if(tokenVersion===versionAtStart)setToken(null);return null}
 })()
 const shared=request.finally(()=>{if(refreshFlight===shared)refreshFlight=null})
 refreshFlight=shared
 return shared
}
export async function api<T=any>(path:string,init:RequestInit={},retried=false):Promise<T>{
 const response=await send(path,init)
 if(response.status===401&&accessToken&&!retried&&!path.startsWith('/auth/')){
  const renewed=await restoreSession()
  if(renewed)return api<T>(path,init,true)
 }
 return parse<T>(response)
}
export async function upload(path:string,file:File):Promise<any>{
 const data=new FormData();data.append('file',file)
 const response=await send(path,{method:'POST',body:data})
 return parse(response)
}
export async function downloadAsset(path:string):Promise<string>{
 let response=await send(path)
 if(response.status===401&&accessToken){const renewed=await restoreSession();if(renewed)response=await send(path)}
 if(!response.ok){await parse(response);throw new Error('Unable to load this file')}
 return URL.createObjectURL(await response.blob())
}
export const asset=(path:string)=>'/assets/'+path
