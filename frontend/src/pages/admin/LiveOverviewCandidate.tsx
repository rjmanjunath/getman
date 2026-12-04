import { useEffect, useState } from "react";

type Counts = { status: string; total: number; task_type?: string }[];
export type Overview = { operations: { auctions_by_status: Counts; tasks_by_type_status: Counts; vendors_by_status: Counts }; telemetry: null };
export default function LiveOverviewCandidate({read}: {read: (signal: AbortSignal) => Promise<Overview>}) {
    const [data,setData] = useState<Overview|null>(null);
    const [failed,setFailed] = useState(false);
    useEffect(() => {
        const controller = new AbortController();
        setData(null); setFailed(false);
        void read(controller.signal).then(value => {if (!controller.signal.aborted) setData(value);}).catch(() => {if (!controller.signal.aborted) setFailed(true);});
        return () => controller.abort();
    }, [read]);
    const sum = (rows: Counts, filter: (r: Counts[number])=>boolean) => rows.filter(filter).reduce((n,r)=>n+r.total,0);
    return <section aria-label="Operations overview"><h2>Operations overview</h2>
        {!data && <p role="status">{failed ? "Operational metrics unavailable" : "Loading operational metrics"}</p>}
        {data && <dl><dt>Approved vendors</dt><dd>{sum(data.operations.vendors_by_status,r=>r.status==="APPROVED")}</dd><dt>Auctions marked OPEN</dt><dd>{sum(data.operations.auctions_by_status,r=>r.status==="OPEN")}</dd><dt>Tasks awaiting approval</dt><dd>{sum(data.operations.tasks_by_type_status,r=>["AWAITING_VENDOR_APPROVAL","AWAITING_FINAL_APPROVAL"].includes(r.status))}</dd></dl>}
        <p>Device monitoring unavailable until telemetry verification.</p>
    </section>;
}

