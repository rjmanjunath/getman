/** GETMAN V1 - Shared ADMIN sidebar. */
import { adminNavigation } from "../pages/admin/adminNavigation";

import BrandMark from "./BrandMark";
import NavigationIcon from "./NavigationIcon";
import "../styles/brand.css";

type Props = {
    collapsed: boolean;
    activePage: string;
    onToggle: () => void;
    onSelect: (page: string) => void;
};

export default function AdminSidebar(props: Props) {
    return (
        <aside className={props.collapsed ? "admin-sidebar collapsed" : "admin-sidebar"}>
            <header className="sidebar-brand">
                {props.collapsed ? <strong>GETMAN</strong> :
                    <BrandMark subtitle="Admin Console" />}
                <button type="button" onClick={props.onToggle}
                    aria-expanded={!props.collapsed} aria-controls="admin-navigation">
                    {props.collapsed ? "Expand" : "Collapse"}
                </button>
            </header>
            {/* Navigation visibility never grants backend permissions. */}
            <nav id="admin-navigation" aria-label="Admin navigation" hidden={props.collapsed}>
                {adminNavigation.map(group => (
                    <section key={group.title} className="sidebar-group">
                        <h2>{group.title}</h2>
                        {group.items.map(item => (
                            <button key={item} type="button"
                                aria-current={props.activePage === item ? "page" : undefined}
                                onClick={() => props.onSelect(item)}>
                                <NavigationIcon page={item} />
                                <span>{item}</span>
                            </button>
                        ))}
                    </section>
                ))}
            </nav>
        </aside>
    );
}
