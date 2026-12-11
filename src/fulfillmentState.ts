import type { Obligation } from './types'

export const stateLabel:Record<string,string> = {
  rectifying:'待整改', rechecking:'待复验', candidate:'待确认', ready:'待办理', blocked:'待前置完成', overdue:'已逾期', done:'已完成'
}
export function taskState(item:Obligation) {
  return item.display_status || (item.status==='active'?'ready':item.status)
}
export function sourceLabel(kind:string|undefined,id:string) {
  if(kind==='attachment') return '附件 '+id
  return id==='0'?'合同前文':'第 '+id+' 条'
}
