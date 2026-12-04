import VendorManagementCandidate from "./VendorManagementCandidate";
import type {ConsoleRole} from "../../navigation/roleNavigation";
export function renderVendorModule(role:ConsoleRole,page:string){
 if((role==="ADMIN"||role==="SUPER_ADMIN")&&page==="Vendors")return <div className="sa-card ui-table-wrap"><VendorManagementCandidate role={role}/></div>;
 if(role==="SUBADMIN"&&page==="Create Vendor")return <div className="sa-card"><p>Explicit VENDOR_CREATE permission required. Server authorization is mandatory.</p><VendorManagementCandidate role={role}/></div>;
 return null;
}
