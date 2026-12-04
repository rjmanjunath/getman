import VendorManagementCandidate from "./VendorManagementCandidate";
import { useState } from "react";
import BrandMark from "../../components/BrandMark";
import NavigationIcon from "../../components/NavigationIcon";
import "../../styles/brand.css";
import "../../styles/super-admin.css";
const groups = [
 ["Overview", "Dashboard", "Live Operations Map", "Safety Alarms"],
 ["Administration", "Admin Management", "Subadmin Management", "Customers", "Permissions"],
 ["Devices", "Devices", "Gas Consumption", "Consumption Configuration"],
 ["Operations", "Vendors", "Drivers & Vehicles", "Technicians", "Auctions", "Gas Filling Tasks", "Service Tasks"],
 ["Finance", "Invoices", "Payments", "Vendor Settlements", "Payouts"],
 ["System", "Reports", "Audit Logs", "Settings"]
];
const metrics = ["Total devices", "Online devices", "Offline devices", "Approved vendors", "Available drivers", "Open auctions", "Active gas filling tasks", "Active service tasks", "Pending approvals"];
export default function SuperAdminHome({busy,onLogout}:{busy:boolean;onLogout:()=>void}) {
 const [page,setPage]=useState("Dashboard");
 const [collapsed,setCollapsed]=useState(false);
 return <div className="sa-shell">
  <header className="sa-top"><BrandMark subtitle="Super Admin Console"/><span className="sa-role">Super Admin</span><button disabled={busy} onClick={onLogout}>{busy?"Signing out…":"Logout"}</button></header>
  <div className="sa-body"><aside className="sa-side"><button aria-expanded={!collapsed} aria-controls="sa-nav" onClick={()=>setCollapsed(v=>!v)}>{collapsed?"Show menu":"Hide menu"}</button>
  <nav id="sa-nav" hidden={collapsed} aria-label="Super Admin navigation">{groups.map(([group,...items])=><section key={group}><h2>{group}</h2>{items.map(item=><button key={item} aria-current={page===item?"page":undefined} onClick={()=>setPage(item)}><NavigationIcon page={item}/>{item}</button>)}</section>)}</nav></aside>
  <main className="sa-main"><h1>{page==="Dashboard"?"Super Admin Dashboard":page}</h1><p>GETMAN V1 · Authenticated administration</p>
  {page==="Dashboard"?<><p role="status">Live metrics are not connected yet.</p><div className="sa-grid">{metrics.map(label=><section className="sa-card" key={label}><h2>{label}</h2><strong aria-label="Data unavailable">—</strong><small>Not connected</small></section>)}</div><section className="sa-card"><h2>Recent activity</h2><p>Audit integration pending.</p></section></>:page==="Vendors"?<VendorManagementCandidate role="SUPER_ADMIN"/>:<section className="sa-card"><h2>{page}</h2><p role="status">Module integration pending. No operations are enabled.</p></section>}
  </main></div></div>;
}
