import {accountApi} from "../../user-management/accountApi";
import {AccountManagement} from "../../user-management/AccountManagement";

export default function VendorManagementCandidate({role}: {role: string}) {
  if (role !== "SUPER_ADMIN" && role !== "ADMIN" && role !== "SUBADMIN") return null;
  return <AccountManagement actor={role} role="VENDOR" api={accountApi}/>;
}
