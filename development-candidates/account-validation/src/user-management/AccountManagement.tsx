import {useEffect, useRef, useState} from "react";
import type {FormEvent} from "react";
import type {ConsoleRole} from "../navigation/roleNavigation";
import {
  accountLabels, buildPayload, canCreateAccount, correctionFields, createFields,
  passwordFields, requiresVendor, usernameSuggestion,
} from "./accountTypes";
import type {
  AccountDraft, AccountManagementApi, AccountPage, AccountRole, AccountRow,
  LifecycleAction, VendorOption,
} from "./accountTypes";
import "./accountManagement.css";
import {
  validateAccountDraft, indiaToday,
} from "./accountValidation";
import type {FieldErrors} from "./accountValidation";

interface Props {
  role: AccountRole;
  actor: ConsoleRole;
  api: AccountManagementApi;
}

type SelectedAction = {action: LifecycleAction; account: AccountRow};

export function AccountManagement(props: Props) {
  return <AccountManagementBody key={props.actor + ":" + props.role} {...props}/>;
}

function AccountManagementBody({role, actor, api}: Props) {
  const label = accountLabels[role];
  const canCreate = canCreateAccount(actor, role);
  const selectVendor = actor === "SUPER_ADMIN" && requiresVendor(role);
  const canReview = (actor === "ADMIN" || actor === "SUPER_ADMIN") &&
    (role === "VENDOR" || requiresVendor(role));
  const creatorView = actor === "VENDOR" || actor === "SUBADMIN";
  const scopedSearch = creatorView || (actor === "ADMIN" && role === "SUBADMIN");

  const [tab, setTab] = useState<"monitor" | "create">("monitor");
  const [draft, setDraft] = useState<AccountDraft>({});
  const [editingUsername, setEditingUsername] = useState(false);
  const [vendors, setVendors] = useState<VendorOption[]>([]);
  const [data, setData] = useState<AccountPage | null>(null);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [fieldErrors, setFieldErrors] =
    useState<FieldErrors>({});
  const [message, setMessage] = useState("");
  const [selected, setSelected] = useState<SelectedAction | null>(null);
  const [reason, setReason] = useState("");
  const [corrections, setCorrections] = useState<AccountDraft>({});
  const [profile, setProfile] = useState<Record<string, unknown> | null>(null);
  const submitting = useRef(false);

  useEffect(() => {
    if (tab !== "monitor") return;
    let current = true;
    setLoading(true);
    setData(null);
    api.list(role, search, status, page)
      .then(result => { if (current) setData(result); })
      .catch(problem => { if (current) setError(errorMessage(problem)); })
      .finally(() => { if (current) setLoading(false); });
    return () => { current = false; };
  }, [api, role, tab, search, status, page, refresh]);

  useEffect(() => {
    if (tab !== "create" || !selectVendor) return;
    let current = true;
    setVendors([]);
    api.vendors()
      .then(result => { if (current) setVendors(result); })
      .catch(problem => { if (current) setError(errorMessage(problem)); });
    return () => { current = false; };
  }, [api, tab, selectVendor]);

  function switchTab(next: "monitor" | "create") {
    setFieldErrors({});
    setSelected(null);
    setProfile(null);
    setError("");
    setMessage("");
    setDraft(previous => ({...previous, password: "", confirm_password: ""}));
    setTab(next);
  }

  function resetDraft() {
    setFieldErrors({});
    setError("");
    setDraft({});
    setEditingUsername(false);
  }

  function update(name: string, value: string) {
    setFieldErrors(previous => {
      const next = {...previous};
      delete next[name];
      if (name === "password") delete next.confirm_password;
      if (name === "full_name" && !editingUsername) {
        delete next.username;
      }
      return next;
    });
    if (name === "username") setEditingUsername(true);
    setDraft(previous => ({
      ...previous,
      [name]: value,
      ...(name === "full_name" && !editingUsername ? {username: usernameSuggestion(value)} : {}),
    }));
  }

  async function submitCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canCreate || submitting.current) return;
    setMessage("");
    setError("");

    const validation = validateAccountDraft(
      role, draft, selectVendor,
    );

    setFieldErrors(validation);

    if (Object.keys(validation).length > 0) {
      setError("Please correct the highlighted fields.");
      const first = Object.keys(validation)[0];
      const control = first
        ? event.currentTarget.elements.namedItem(first)
        : null;

      if (control instanceof HTMLElement) {
        control.focus();
      }
      return;
    }

    submitting.current = true;
    setSaving(true);
    try {
      const result = await api.create(role, buildPayload(role, draft, selectVendor));
      resetDraft();
      setMessage(result === "ACTIVE" ? `${label} account created.` : `${label} submitted for Admin approval.`);
      setPage(1);
      setSearch("");
      setStatus("");
      setRefresh(value => value + 1);
      setTab("monitor");
    } catch (problem) {
      setError(errorMessage(problem));
      setDraft(previous => ({...previous, password: "", confirm_password: ""}));
    } finally {
      submitting.current = false;
      setSaving(false);
    }
  }

  function chooseAction(account: AccountRow, action: LifecycleAction) {
    setSelected({account, action});
    setError("");
    setMessage("");
    setReason("");
    setCorrections({});
  }

  async function openProfile(account: AccountRow) {
    setProfile(null);
    setSelected(null);
    setError("");
    setSaving(true);
    try {
      setProfile(await api.vendorProfile(account.id));
    } catch (problem) {
      setError(errorMessage(problem));
    } finally {
      setSaving(false);
    }
  }

  async function submitLifecycle(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected || submitting.current) return;
    const {account, action} = selected;
    const trimmedReason = reason.trim();
    const payload = action === "reject" ? {reason: trimmedReason} : action === "resubmit"
      ? Object.fromEntries(Object.entries(corrections).map(([key, value]) => [key, value.trim() || null]))
      : undefined;
    if (action === "reject" && (Array.from(trimmedReason).length < 5 ||
        Array.from(trimmedReason).length > 1000 || /\p{C}/u.test(trimmedReason))) {
      setError("Enter a rejection reason of 5 to 1,000 characters.");
      return;
    }
    if (action === "resubmit" && Object.keys(corrections).length === 0) {
      setError("Enter at least one profile correction.");
      return;
    }
    submitting.current = true;
    setSaving(true);
    setError("");
    try {
      await api.lifecycle(role, account.id, action, payload);
      setMessage({approve: "Account approved.", reject: "Account rejected.", resubmit: "Account resubmitted."}[action]);
      setSelected(null);
      setRefresh(value => value + 1);
    } catch (problem) {
      setError(errorMessage(problem));
    } finally {
      submitting.current = false;
      setSaving(false);
    }
  }

  return (
    <section className="gum-page">
      <header className="gum-heading"><h2>{label} Management</h2></header>
      <nav className="gum-tabs" aria-label="Account management">
        <button type="button" disabled={saving} aria-pressed={tab === "monitor"} onClick={() => switchTab("monitor")}>
          Monitor accounts
        </button>
        {canCreate && <button type="button" disabled={saving} aria-pressed={tab === "create"} onClick={() => switchTab("create")}>
          Create account
        </button>}
      </nav>
      {error && <p role="alert" className="gum-error">{error}</p>}
      {message && <p role="status" className="gum-success">{message}</p>}

      {tab === "create" ? (
        <form className="gum-panel" noValidate onSubmit={submitCreate}>
          <div className="gum-grid">
            {[...createFields(role), ...passwordFields].map(field => (
              <label key={field.name} className="gum-field">
                <span>{field.label}
                  {field.required
                    ? <span className="gum-required"> *</span>
                    : <small className="gum-optional"> (optional)</small>}
                </span>
                <input name={field.name} type={field.type ?? "text"} value={draft[field.name] ?? ""}
                  required={field.required} maxLength={field.maxLength} disabled={saving}
                  max={field.name === "date_of_birth" ? indiaToday() : undefined}
                  inputMode={field.type === "tel" ? "tel" : undefined}
                  aria-invalid={Boolean(fieldErrors[field.name])}
                  aria-describedby={fieldErrors[field.name]
                    ? `gum-error-${field.name}` : undefined}
                  autoComplete={field.type === "password" ? "new-password" : undefined}
                  onChange={event => update(field.name, event.target.value)}/>
                {fieldErrors[field.name] && (
                  <small id={`gum-error-${field.name}`}
                    className="gum-field-error">
                    {fieldErrors[field.name]}
                  </small>
                )}
              </label>
            ))}
            {selectVendor && <label className="gum-field">
              <span>Associated vendor
                <span className="gum-required"> *</span>
              </span>
              <select name="vendor_id"
                aria-invalid={Boolean(fieldErrors.vendor_id)}
                aria-describedby={fieldErrors.vendor_id
                  ? "gum-error-vendor_id" : undefined}
                required value={draft.vendor_id ?? ""} onChange={event => update("vendor_id", event.target.value)} disabled={saving}>
                <option value="">Select vendor</option>
                {vendors.map(vendor => <option key={vendor.id} value={vendor.id}>{vendor.name}</option>)}
              </select>
              {fieldErrors.vendor_id && (
                <small id="gum-error-vendor_id"
                  className="gum-field-error">
                  {fieldErrors.vendor_id}
                </small>
              )}
            </label>}
          </div>
          <p>Password must have at least 8 characters and fit within 72 UTF-8 bytes.</p>
          <div className="gum-actions">
            <button type="button" disabled={saving} onClick={resetDraft}>Clear</button>
            <button type="submit" disabled={saving} className="gum-primary">{saving ? "Creating…" : `Create ${label}`}</button>
          </div>
        </form>
      ) : (
        <div className="gum-panel">
          <div className="gum-summary">
            <div>Total accounts<strong>{data?.total ?? "—"}</strong></div>
            <div>Active<strong>{data?.active ?? "—"}</strong></div>
            <div>Inactive<strong>{data?.inactive ?? "—"}</strong></div>
          </div>
          <div className="gum-filters">
            <input aria-label="Search accounts" placeholder={scopedSearch ? "Search name or email" : "Search name, email or username"} value={search}
              onChange={event => { setPage(1); setSearch(event.target.value); setError(""); }}/>
            <select aria-label="Account status" value={status}
              onChange={event => { setPage(1); setStatus(event.target.value); setError(""); }}>
              <option value="">All statuses</option>
              <option value="ACTIVE">Active</option><option value="PENDING">Pending</option>
              <option value="SUSPENDED">Suspended</option><option value="DISABLED">Disabled</option>
            </select>
            <button type="button" disabled={loading || saving} onClick={() => { setError(""); setRefresh(value => value + 1); }}>Refresh</button>
          </div>
          {selected && <form className="gum-panel" onSubmit={submitLifecycle}>
            <h3>{selected.action === "approve" ? "Approve" : selected.action === "reject" ? "Reject" : "Resubmit"} {selected.account.full_name}</h3>
            {selected.action === "reject" && <label className="gum-field">Reason
              <textarea required maxLength={1000} value={reason} disabled={saving} onChange={event => setReason(event.target.value)}/>
            </label>}
            {selected.action === "resubmit" && <>
              <p>Enter only the fields that need correction.</p>
              <div className="gum-grid">
                {correctionFields(role).map(field => <label key={field.name} className="gum-field">
                  <span>{field.label}</span>
                  <input type={field.type ?? "text"} maxLength={field.maxLength} value={corrections[field.name] ?? ""}
                    disabled={saving} onChange={event => setCorrections(previous => ({...previous, [field.name]: event.target.value}))}/>
                </label>)}
              </div>
            </>}
            <div className="gum-actions">
              <button type="button" disabled={saving} onClick={() => setSelected(null)}>Cancel</button>
              <button type="submit" disabled={saving} className="gum-primary">{saving ? "Saving…" : "Confirm"}</button>
            </div>
          </form>}
          {profile && <section className="gum-panel" aria-label="Vendor profile">
            <h3>Vendor profile</h3>
            <dl>{[
              ["public_id", "Public ID"], ["business_name", "Business name"],
              ["registration_number", "Registration number"], ["status", "Status"],
              ["full_name", "Full name"], ["email", "Email"], ["phone", "Mobile number"],
            ].map(([key, name]) => <div key={key}><dt>{name}</dt><dd>{String(profile[key!] ?? "—")}</dd></div>)}</dl>
            <button type="button" onClick={() => setProfile(null)}>Close profile</button>
          </section>}
          <div className="gum-table-wrap">
            <table className="gum-table">
              <thead><tr><th>ID</th><th>Full name</th><th>Username</th><th>Status</th>
                {(canReview || creatorView) && <th>Actions</th>}
              </tr></thead>
              <tbody>{data?.items.map(account => <tr key={account.id}>
                <td>{account.id}</td><td>{account.full_name}</td><td>{account.username}</td><td>{account.status}</td>
                {(canReview || creatorView) && <td>
                  {actor === "ADMIN" && role === "VENDOR" && (
                    <button type="button" disabled={saving} onClick={() => void openProfile(account)}>View profile</button>
                  )}
                  {canReview && account.status === "PENDING" && <>
                    <button type="button" disabled={saving} onClick={() => chooseAction(account, "approve")}>Approve</button>
                    <button type="button" disabled={saving} onClick={() => chooseAction(account, "reject")}>Reject</button>
                  </>}
                  {creatorView && account.can_resubmit && <button type="button" disabled={saving} onClick={() => chooseAction(account, "resubmit")}>Resubmit</button>}
                </td>}
              </tr>)}</tbody>
            </table>
          </div>
          {loading && <p role="status">Loading accounts…</p>}
          {!loading && data?.items.length === 0 && <p>No matching accounts.</p>}
          <div className="gum-actions">
            <button type="button" disabled={loading || page <= 1} onClick={() => setPage(p => p - 1)}>Previous</button>
            <span>Page {page}</span>
            <button type="button" disabled={loading || !data || page * 25 >= data.total} onClick={() => setPage(p => p + 1)}>Next</button>
          </div>
        </div>
      )}
    </section>
  );
}

function errorMessage(problem: unknown) {
  return problem instanceof Error ? problem.message : "Account request failed.";
}
