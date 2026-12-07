export type ConsoleRole="SUPER_ADMIN"|"ADMIN"|"SUBADMIN"|"VENDOR";
export type NavGroup={label:string;items:string[]};
export const roleLabel:Record<ConsoleRole,string>={SUPER_ADMIN:"Super Admin",ADMIN:"Admin",SUBADMIN:"Subadmin",VENDOR:"Vendor"};
export function isConsoleRole(role:string):role is ConsoleRole{return Object.prototype.hasOwnProperty.call(roleLabel,role);}
export function navigationFor(role:ConsoleRole):NavGroup[]{
 if(role==="VENDOR")return [{label:"Overview",items:["Dashboard","Live Operations Map","Safety Alarms","Devices"]},{label:"Operations",items:["Own Profile","Drivers & Vehicles","Technicians","Auctions","Gas Filling Tasks","Service Tasks"]},{label:"Finance",items:["Invoices","Settlements","Payouts"]},{label:"System",items:["Reports","Settings"]}];
 const common=[{label:"Overview",items:["Dashboard","Live Operations Map","Safety Alarms"]},{label:"Devices",items:["Devices","Gas Consumption"]}];
 if(role==="SUBADMIN")return [...common,{label:"Operations",items:["Vendors","Auctions"]},{label:"System",items:["Settings"]}];
 if(role!=="ADMIN"&&role!=="SUPER_ADMIN")return [];
 return [...common,{label:"Administration",items:[...(role==="SUPER_ADMIN"?["Super Admin Management","Admin Management"]:[]),"Subadmin Management","Customers","Permissions"]},{label:"Operations",items:["Vendors","Drivers & Vehicles","Technicians","Auctions","Gas Filling Tasks","Service Tasks"]},{label:"Finance",items:["Invoices","Payments","Settlements","Payouts"]},{label:"System",items:["Reports","Audit Logs","Settings"]}];
}
