export type Role = 'SUPER_ADMIN'|'ADMIN'|'SUBADMIN'|'VENDOR';
export type Auction = {id:string; type:'GAS_FILLING'|'SERVICE'; device:string; site:string; status:string; level:number; target:number; deadline:string; durationHours?:number; priority?:string; instructions?:string; serviceScope?:string; estimatedLitres?:number; capacityLitres?:number};
export const seed:Auction[] = [
{id:'DEMO-AUC-001',type:'GAS_FILLING',device:'DEMO-001',site:'Site A',status:'OPEN',level:24,target:85,deadline:'2026-12-08T18:00'},
{id:'DEMO-AUC-002',type:'SERVICE',device:'DEMO-002',site:'Site B',status:'PENDING_APPROVAL',level:52,target:90,deadline:'2026-12-09T18:00'},
{id:'DEMO-AUC-003',type:'GAS_FILLING',device:'DEMO-003',site:'Site C',status:'CLOSED',level:18,target:90,deadline:'2026-12-07T10:00'}];
export const admin = (r:Role)=>r==='ADMIN'||r==='SUPER_ADMIN';
