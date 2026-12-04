import {useState} from "react";
export type VendorRow={id:string;public_id:string;business_name:string;status:string};
export default function VendorListCandidate({rows,approve,canApprove}:{rows:VendorRow[];approve:(id:string)=>Promise<void>;canApprove:boolean}){
 const [busy,setBusy]=useState(false);const [message,setMessage]=useState("");
 return <section><h2>Vendors</h2><table><thead><tr><th>Reference</th><th>Business</th><th>Status</th><th>Action</th></tr></thead><tbody>{rows.map(v=><tr key={v.id}><td>{v.public_id}</td><td>{v.business_name}</td><td>{v.status}</td><td>{canApprove&&v.status==="PENDING"&&<button disabled={busy} onClick={async()=>{if(busy||!window.confirm("Approve this vendor?"))return;setBusy(true);try{await approve(v.id);setMessage("Approval successful");}catch{setMessage("Approval failed or outcome unknown. Refresh before retrying.");}finally{setBusy(false);}}}>Approve</button>}</td></tr>)}</tbody></table><p role="status">{message}</p></section>;
}

