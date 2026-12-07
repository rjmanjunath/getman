import VendorManagementCandidate from "./VendorManagementCandidate";
import type {ConsoleRole} from "../../navigation/roleNavigation";
export function renderVendorModule(role:ConsoleRole,page:string){
 if(role!=="VENDOR"&&page==="Vendors")return <VendorManagementCandidate role={role}/>;
 return null;
}
