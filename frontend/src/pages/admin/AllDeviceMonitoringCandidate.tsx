import {useEffect,useState} from "react";
type Device={device_id:string;gas_percentage:number|null;tank_pressure_bar:number|null;line_pressure_bar:number|null;detector_percentage:number|null;connectivity:"UNKNOWN"};
export default function AllDeviceMonitoringCandidate({read}:{read:(signal:AbortSignal)=>Promise<{devices:Device[]}>}) {
 const [devices,setDevices]=useState<Device[]|null>(null);
 const [failed,setFailed]=useState(false);
 useEffect(()=>{const c=new AbortController();setDevices(null);setFailed(false);void read(c.signal).then(r=>{if(!c.signal.aborted)setDevices(r.devices);}).catch(()=>{if(!c.signal.aborted)setFailed(true);});return()=>c.abort();},[read]);
 return <section><h2>All device monitoring</h2><p>Reference conversions only. Connectivity and alarms not verified.</p>{devices===null?<p role="status">{failed?"Monitoring unavailable":"Loading"}</p>:<><p>{devices.length} devices</p><table><thead><tr><th>Device</th><th>Gas %</th><th>Tank bar</th><th>Line bar</th><th>Connectivity</th></tr></thead><tbody>{devices.map(d=><tr key={d.device_id}><td>{d.device_id}</td><td>{d.gas_percentage??"—"}</td><td>{d.tank_pressure_bar??"—"}</td><td>{d.line_pressure_bar??"—"}</td><td>Unknown</td></tr>)}</tbody></table></>}</section>;
}

