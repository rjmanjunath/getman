import {useState} from "react";
export type VendorInput={username:string;email:string;password:string;full_name:string;business_name:string;registration_number:string|null;phone:string|null};
export default function VendorCreateCandidate({create}:{create:(body:VendorInput)=>Promise<void>}){
 const [busy,setBusy]=useState(false); const [message,setMessage]=useState("");
 return <form onSubmit={async e=>{e.preventDefault();if(busy)return;const form=e.currentTarget;const d=new FormData(form);const get=(k:string)=>String(d.get(k)??"");if(get("password")!==get("confirm")){setMessage("Passwords differ");return;}setBusy(true);setMessage("");try{await create({username:get("username"),email:get("email"),password:get("password"),full_name:get("full_name"),business_name:get("business_name"),registration_number:get("registration_number")||null,phone:get("phone")||null});form.reset();setMessage("Vendor created; pending approval");}catch{setMessage("Creation failed or outcome unknown. Check vendor list before retrying.");}finally{setBusy(false);}}}>
 <h2>Create vendor</h2><fieldset disabled={busy}>{["business_name","registration_number","full_name","phone","email","username","password","confirm"].map(k=><label key={k} style={{display:"block"}}>{k.replaceAll("_"," ")}<input name={k} type={k==="email"?"email":k==="password"||k==="confirm"?"password":"text"} required={!['registration_number','phone'].includes(k)} autoComplete={k==="password"||k==="confirm"?"new-password":"off"}/></label>)}<button type="submit">Create vendor</button></fieldset><p role="status">{message}</p></form>;
}

