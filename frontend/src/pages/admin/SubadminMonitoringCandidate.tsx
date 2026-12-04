import {useEffect,useState} from "react";
type Device={device_id:string;telemetry_available:boolean;connectivity:"UNKNOWN"};
export default function SubadminMonitoringCandidate({read}:{read:(signal:AbortSignal)=>Promise<{devices:Device[]}>}) {
 const [devices,setDevices]=useState<Device[]|null>(null);
 const [failed,setFailed]=useState(false);
 useEffect(()=>{const c=new AbortController();setDevices(null);setFailed(false);void read(c.signal).then(r=>{if(!c.signal.aborted)setDevices(r.devices);}).catch(()=>{if(!c.signal.aborted)setFailed(true);});return()=>c.abort();},[read]);
 return <section aria-label="Assigned device monitoring"><h2>Assigned devices</h2>{devices===null?<p role="status">{failed?"Monitoring unavailable":"Loading monitoring"}</p>:<><p>{devices.length} authorized devices</p><ul>{devices.map(d=><li key={d.device_id}>{d.device_id} — {d.telemetry_available?"Telemetry record available":"No telemetry record"} — Connectivity unknown</li>)}</ul></>}</section>;
}

