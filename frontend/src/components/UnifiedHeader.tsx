import BrandMark from "./BrandMark";
import {roleLabel} from "../navigation/roleNavigation";
import type {ConsoleRole} from "../navigation/roleNavigation";
export default function UnifiedHeader({role,busy,onLogout}:{role:ConsoleRole;busy:boolean;onLogout:()=>void}){return <header className="sa-top"><BrandMark subtitle="GETMAN Console"/><span className="sa-role">{roleLabel[role]}</span><button disabled={busy} onClick={onLogout}>{busy?"Signing out…":"Logout"}</button></header>;}
