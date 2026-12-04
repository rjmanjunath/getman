import {useState} from 'react';
import {vendorRequest} from '../../auth/sessionStore';
import VendorCreateCandidate from './VendorCreateCandidate';
import VendorListCandidate from './VendorListCandidate';
import type {VendorRow} from './VendorListCandidate';
export default function VendorManagementCandidate({role}:{role:string}) {
 const [rows,setRows]=useState<VendorRow[]>([]);const [message,setMessage]=useState('');const [busy,setBusy]=useState(false);
 const canList=role==='ADMIN'||role==='SUPER_ADMIN';
 const [profile,setProfile]=useState<Record<string,unknown>|null>(null);
 async function details(id:string){setProfile(null);setBusy(true);try{const result=await vendorRequest('profile',undefined,id);if(!result||typeof result!=='object')throw new Error('Invalid profile');setProfile(result as Record<string,unknown>);}catch{setMessage('Profile unavailable');}finally{setBusy(false);}}

 async function load(){setBusy(true);try{const result=await vendorRequest('list') as {vendors:VendorRow[]};if(!Array.isArray(result.vendors))throw new Error('Invalid response');setRows(result.vendors);setMessage('Latest 100 vendors');}catch{setRows([]);setMessage('List unavailable');}finally{setBusy(false);}}
 return <section><VendorCreateCandidate create={async body=>{await vendorRequest('create',body);if(canList)await load();}}/>{canList&&<><button disabled={busy} onClick={()=>void load()}>Refresh vendors</button><div>{rows.map(v=><button key={v.id} disabled={busy} onClick={()=>void details(v.id)}>View {v.public_id}</button>)}</div>{profile&&<section className="sa-card"><h3>Vendor profile</h3><button onClick={()=>setProfile(null)}>Close</button><dl>{['public_id','business_name','registration_number','status','full_name','email','phone'].map(k=><div key={k}><dt>{k.replaceAll('_',' ')}</dt><dd>{String(profile[k]??'—')}</dd></div>)}</dl></section>}<VendorListCandidate rows={rows} canApprove={true} approve={async id=>{await vendorRequest('approve',undefined,id);await load();}}/></>}<p role="status">{message}</p></section>;
}
