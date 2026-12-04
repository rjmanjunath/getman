import {useState} from "react";
import type {ReactNode} from "react";
import UnifiedHeader from "../components/UnifiedHeader";
import UnifiedSidebar from "../components/UnifiedSidebar";
import {navigationFor} from "../navigation/roleNavigation";
import type {ConsoleRole} from "../navigation/roleNavigation";
import "../styles/brand.css";
import "../styles/super-admin.css";
import "../styles/unified-console.css";
export default function UnifiedShell({role,busy,onLogout,renderPage}:{role:ConsoleRole;busy:boolean;onLogout:()=>void;renderPage:(page:string)=>ReactNode}){
 const [page,setPage]=useState("Dashboard");const [collapsed,setCollapsed]=useState(false);
 const groups=navigationFor(role);const active=groups.some(g=>g.items.includes(page))?page:"Dashboard";
 return <div className="sa-shell unified-console"><UnifiedHeader role={role} busy={busy} onLogout={onLogout}/><div className="sa-body"><UnifiedSidebar groups={groups} page={active} collapsed={collapsed} toggle={()=>setCollapsed(v=>!v)} select={setPage}/><main className="sa-main"><h1>{active}</h1><div key={active}>{renderPage(active)}</div></main></div></div>;
}
