import {serviceMessage} from './serviceMessage'

export async function streamRequest<T>(url:string, body:unknown, preview:(text:string)=>void, signal?:AbortSignal):Promise<T>{
  const response=await fetch('/api'+url+'/stream',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),signal})
  if(!response.ok||!response.body){
    const err=await response.json().catch(()=>({}))
    throw new Error(serviceMessage(typeof err.detail==='string'?err.detail:'生成请求失败'))
  }
  const reader=response.body.getReader()
  const decoder=new TextDecoder()
  let buffer=''
  try{
    while(true){
      const {value,done}=await reader.read()
      buffer+=decoder.decode(value,{stream:!done})
      let end=buffer.indexOf('\n')
      while(end>=0){
        const event=JSON.parse(buffer.slice(0,end))
        buffer=buffer.slice(end+1)
        if('preview' in event)preview(event.preview)
        if('result' in event)return event.result as T
        if('error' in event)throw new Error(serviceMessage(String(event.error)))
        end=buffer.indexOf('\n')
      }
      if(done)throw new Error('生成连接提前结束，请重试。')
    }
  }finally{reader.releaseLock()}
}
