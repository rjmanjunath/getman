import {AuctionManagement} from "../auction-management/AuctionManagement";
import {accountApi} from "../user-management/accountApi";
import {AccountManagement} from "../user-management/AccountManagement";
import LiveMonitoring from "./LiveMonitoring";
import GasConsumption from "./GasConsumption";
import OwnVendorDashboard from "./OwnVendorDashboard";
import OwnVendorProfile from "./OwnVendorProfile";
import UnifiedShell from "../layouts/UnifiedShell";
import ConsoleCards from "../components/ConsoleCards";
import type {ConsoleRole} from "../navigation/roleNavigation";
import {renderVendorModule} from "./admin/UnifiedVendorModule";
export default function UnifiedConsole({role,busy,onLogout}:{role:ConsoleRole;busy:boolean;onLogout:()=>void}){
 return <UnifiedShell role={role} busy={busy} onLogout={onLogout} renderPage={page=>{

 if(role==="SUPER_ADMIN" && page==="Super Admin Management")return <AccountManagement actor={role} role="SUPER_ADMIN" api={accountApi}/>;
 if(role==="SUPER_ADMIN" && page==="Admin Management")return <AccountManagement actor={role} role="ADMIN" api={accountApi}/>;
 if((role==="SUPER_ADMIN" || role==="ADMIN") && page==="Subadmin Management")return <AccountManagement actor={role} role="SUBADMIN" api={accountApi}/>;
 if(role==="SUPER_ADMIN" && page==="Vendors")return <AccountManagement actor={role} role="VENDOR" api={accountApi}/>;
 if(role!=="SUBADMIN" && page==="Drivers & Vehicles")return <AccountManagement actor={role} role="DRIVER" api={accountApi}/>;
 if(role!=="SUBADMIN" && page==="Technicians")return <AccountManagement actor={role} role="TECHNICIAN" api={accountApi}/>;

 if(
    (["SUPER_ADMIN","ADMIN","SUBADMIN"] as string[]).includes(role)
    && page==="Gas Consumption"
 )return <GasConsumption/>;
 if(role==="VENDOR"&&page==="Dashboard")return <OwnVendorDashboard/>;
 if((["SUPER_ADMIN","ADMIN","SUBADMIN"] as string[]).includes(role)&&["Dashboard","Devices","Device Management","Device Operation Monitoring","Safety Alarms"].includes(page))return <LiveMonitoring page={page}/>;
 if(page==="Auctions")return <AuctionManagement role={role}/>;
 if(page==="Dashboard")return <><p role="status">Live metrics are not connected yet.</p><ConsoleCards labels={role==="VENDOR"?["Eligible auctions","Own gas filling tasks","Own service tasks","Own settlements"]:["Total devices","Online devices","Offline devices","Safety alarms"]}/></>;
 if(role==="VENDOR"&&page==="Own Profile")return <OwnVendorProfile/>;
 return renderVendorModule(role,page)??<section className="sa-card"><h2>{page}</h2><p role="status">Module integration pending. No operations enabled.</p></section>;
 }}/>;
}
