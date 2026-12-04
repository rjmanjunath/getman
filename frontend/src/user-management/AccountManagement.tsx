import { AccountStatusControls } from "./AccountStatusControls";
import {
  canApproveAccount,
  isApprovalRole
} from "./accountApproval";

import {
  useEffect,
  useState,
  useRef
} from "react";

import type { FormEvent } from "react";

import {
  accountLabels,
  emptyDraft,
  buildPayload,
  requiresVendor
} from "./accountTypes";

import type {
  AccountRole,
  AccountDraft,
  AccountManagementApi,
  AccountPage,
  VendorOption
} from "./accountTypes";

import "./accountManagement.css";

interface Props {
  role: AccountRole;
  api?: AccountManagementApi | undefined;
}

export function AccountManagement(
  {role, api}: Props
) {

  return (
    <AccountManagementBody
      key={role}
      role={role}
      api={api}
    />
  );
}

function AccountManagementBody(
  {role, api}: Props
) {

  const label = accountLabels[role];

  const [tab, setTab] = useState<
    "create" | "monitor"
  >("monitor");

  const [draft, setDraft] =
    useState<AccountDraft>(emptyDraft);

  const [vendors, setVendors] =
    useState<VendorOption[]>([]);

  const [data, setData] =
    useState<AccountPage | null>(null);

  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [refresh, setRefresh] = useState(0);

  const [loading, setLoading] =
    useState(false);

  const [saving, setSaving] =
    useState(false);

  const [message, setMessage] =
    useState("");

  const [error, setError] =
    useState("");

  const submitting = useRef(false);

  const approvalLock = useRef(false);

  const [approving, setApproving] =
    useState<string | null>(null);

  const [approvalNotice, setApprovalNotice] =
    useState("");

  async function approveAccount(
    userId: string,
    fullName: string,
    accountStatus: string
  ) {

    if (
      !api ||
      approvalLock.current ||
      submitting.current ||
      loading ||
      !canApproveAccount(role, accountStatus)
    ) {
      return;
    }

    const confirmed = window.confirm(
      "Approve " + label + " account: " +
      fullName + " (ID " + userId + ")?"
    );

    if (!confirmed) {
      return;
    }

    approvalLock.current = true;
    setApproving(userId);
    setApprovalNotice("");

    try {

      await api.approve(role, userId);

      setApprovalNotice(
        label + " account approved successfully."
      );

    } catch {

      setApprovalNotice(
        "Approval was not confirmed. " +
        "Check the refreshed account status " +
        "before attempting another approval."
      );

    } finally {

      approvalLock.current = false;
      setApproving(null);
      setRefresh(value => value + 1);

    }
  }


  useEffect(() => {

    if (!api || tab !== "monitor") {
      return;
    }

    let cancelled = false;

    setLoading(true);
    setData(null);
    setError("");

    api.list(role, search, status, page)
      .then(result => {

        if (!cancelled) {
          setData(result);
        }

      })
      .catch(() => {

        if (!cancelled) {
          setError(
            "Unable to load account records."
          );
        }

      })
      .finally(() => {

        if (!cancelled) {
          setLoading(false);
        }

      });

    return () => {
      cancelled = true;
    };

  }, [
    api, role, tab,
    search, status, page, refresh
  ]);

  useEffect(() => {

    if (
      !api
      || tab !== "create"
      || !requiresVendor(role)
    ) {
      return;
    }

    let cancelled = false;

    setVendors([]);

    api.vendors()
      .then(result => {

        if (!cancelled) {
          setVendors(result);
        }

      })
      .catch(() => {

        if (!cancelled) {
          setError(
            "Unable to load vendors."
          );
        }

      });

    return () => {
      cancelled = true;
    };

  }, [api, role, tab]);

  function update(
    name: keyof AccountDraft,
    value: string
  ) {

    setDraft(previous => ({
      ...previous,
      [name]: value
    }));
  }

  function changeTab(
    next: "create" | "monitor"
  ) {

    if (approvalLock.current) {
      return;
    }

    setApprovalNotice("");
    setError("");
    setMessage("");
    setDraft(emptyDraft());
    setTab(next);
  }

  async function submit(
    event: FormEvent<HTMLFormElement>
  ) {

    event.preventDefault();

    if (!api || submitting.current) {
      return;
    }

    setError("");
    setMessage("");

    let payload;

    try {
      payload = buildPayload(role, draft);
    } catch (problem) {

      setError(
        problem instanceof Error
          ? problem.message
          : "Invalid form."
      );

      return;
    }

    submitting.current = true;
    setSaving(true);

    try {

      await api.create(role, payload);

      setDraft(emptyDraft());
      setMessage(
        `${label} account created successfully.`
      );

      setPage(1);
      setSearch("");
      setStatus("");
      setRefresh(value => value + 1);
      setTab("monitor");

    } catch {

      setError(
        "Account creation failed. "
        + "Verify the account details."
      );

      setDraft(previous => ({
        ...previous,
        password: "",
        confirm_password: ""
      }));

    } finally {

      submitting.current = false;
      setSaving(false);
    }
  }

  function field(
    name: keyof AccountDraft,
    title: string,
    type = "text",
    required = false
  ) {

    return (
      <label className="gum-field">
        <span>{title}</span>
        <input
          name={name}
          type={type}
          required={required}
          value={draft[name]}
          disabled={saving}
          autoComplete={
            type === "password"
              ? "new-password"
              : undefined
          }
          onChange={event =>
            update(name, event.target.value)
          }
        />
      </label>
    );
  }

  return (
    <section className="gum-page">

      <header className="gum-heading">
        <h2>{label} Management</h2>
      </header>

      <nav className="gum-tabs">

        <button
          type="button"
          disabled={saving}
          aria-pressed={tab === "monitor"}
          onClick={() => changeTab("monitor")}
        >
          Monitor {label}s
        </button>

        <button
          type="button"
          disabled={saving}
          aria-pressed={tab === "create"}
          onClick={() => changeTab("create")}
        >
          + Create {label}
        </button>

      </nav>

      {!api && (
        <p className="gum-notice">
          Development preview.
          Backend integration pending.
        </p>
      )}

      {error && (
        <p role="alert" className="gum-error">
          {error}
        </p>
      )}

      {message && (
        <p role="status" className="gum-success">
          {message}
        </p>
      )}

      {tab === "create" ? (

        <form
          className="gum-panel"
          onSubmit={submit}
        >

          <h3>Create {label}</h3>

          <div className="gum-grid">

            {field(
              "full_name", "Full name",
              "text", true
            )}

            {field(
              "username", "Username",
              "text", true
            )}

            {field(
              "email", "Email address", "email"
            )}

            {field(
              "mobile", "Mobile number", "tel"
            )}

            {role === "VENDOR" && (
              <>
                {field(
                  "business_name",
                  "Business name",
                  "text", true
                )}

                {field(
                  "registration_number",
                  "Registration number"
                )}
              </>
            )}

            {requiresVendor(role) && (
              <label className="gum-field">
                <span>Associated vendor</span>

                <select
                  required
                  disabled={saving || !api}
                  value={draft.vendor_id}
                  onChange={event =>
                    update(
                      "vendor_id",
                      event.target.value
                    )
                  }
                >
                  <option value="">
                    Select vendor
                  </option>

                  {vendors.map(vendor => (
                    <option
                      key={vendor.id}
                      value={vendor.id}
                    >
                      {vendor.name}
                    </option>
                  ))}

                </select>
              </label>
            )}

            {field(
              "password", "Password",
              "password", true
            )}

            {field(
              "confirm_password",
              "Confirm password",
              "password", true
            )}

          </div>

          {(role === "ADMIN"
            || role === "SUBADMIN") && (

            <p>
              All-device monitoring access.
              Operational permissions are
              controlled separately.
            </p>

          )}

          <div className="gum-actions">

            <button
              type="button"
              disabled={saving}
              onClick={() => setDraft(emptyDraft())}
            >
              Clear
            </button>

            <button
              type="submit"
              className="gum-primary"
              disabled={!api || saving}
            >
              {saving
                ? "Creating..."
                : `Create ${label}`}
            </button>

          </div>

        </form>

      ) : (

        <div className="gum-panel">

          <div className="gum-summary">

            <div>
              Total accounts
              <strong>{data?.total ?? "—"}</strong>
            </div>

            <div>
              Active
              <strong>{data?.active ?? "—"}</strong>
            </div>

            <div>
              Inactive
              <strong>{data?.inactive ?? "—"}</strong>
            </div>

          </div>

          <div className="gum-filters">

            <input
              aria-label="Search accounts"
              placeholder="Search name or username"
              value={search}
              onChange={event => {
                setPage(1);
                setSearch(event.target.value);
              }}
            />

            <select
              aria-label="Account status"
              value={status}
              onChange={event => {
                setPage(1);
                setStatus(event.target.value);
              }}
            >
              <option value="">All statuses</option>
              <option value="ACTIVE">Active</option>
              <option value="SUSPENDED">Suspended</option><option value="DISABLED">Disabled</option>
            </select>

            <button
              type="button"
              disabled={!api || loading}
              onClick={() =>
                setRefresh(value => value + 1)
              }
            >
              Refresh
            </button>

          </div>

          {approvalNotice && (
            <p
              role="status"
              aria-live="polite"
              className="gum-approval-notice"
            >
              {approvalNotice}
            </p>
          )}

          <div className="gum-table-wrap">
            <table className="gum-table">

              <thead>
                <tr>
                  <th>ID</th>
                  <th>Full name</th>
                  <th>Username</th>

                  {requiresVendor(role) && (
                    <th>Vendor</th>
                  )}

                  <th>Status</th>

                  {isApprovalRole(role) && (
                    <th>Action</th>
                  )}
                </tr>
              </thead>

              <tbody>

                {data?.items.map(account => (
                  <tr key={account.id}>
                    <td>{account.id}</td>
                    <td>{account.full_name}</td>
                    <td>{account.username}</td>

                    {requiresVendor(role) && (
                      <td>
                        {account.vendor_name ?? "—"}
                      </td>
                    )}

                    <td>
                      {account.status}
                      {(role === "ADMIN" ||
                        role === "SUBADMIN") && (
                        <AccountStatusControls
                          role={role}
                          userId={account.id}
                          status={account.status}
                          onChanged={() =>
                            setRefresh(value => value + 1)
                          }
                        />
                      )}
                    </td>

                    {isApprovalRole(role) && (
                      <td>
                        {canApproveAccount(
                          role,
                          account.status
                        ) ? (
                          <button
                            type="button"
                            className="gum-approve"
                            disabled={
                              !api ||
                              loading ||
                              saving ||
                              approving !== null
                            }
                            onClick={() => {
                              void approveAccount(
                                account.id,
                                account.full_name,
                                account.status
                              );
                            }}
                          >
                            {approving === account.id
                              ? "Approving..."
                              : "Approve"}
                          </button>
                        ) : (
                          <span>—</span>
                        )}
                      </td>
                    )}
                  </tr>
                ))}

              </tbody>

            </table>
          </div>

          {loading && <p>Loading accounts...</p>}

          {!loading
            && data
            && data.items.length === 0 && (
              <p>No matching accounts.</p>
          )}

          <div className="gum-actions">

            <button
              type="button"
              disabled={!api || loading || page <= 1}
              onClick={() => setPage(p => p - 1)}
            >
              Previous
            </button>

            <span>Page {page}</span>

            <button
              type="button"
              disabled={
                !api
                || loading
                || !data
                || data.items.length < 25
                || page * 25 >= data.total
              }
              onClick={() => setPage(p => p + 1)}
            >
              Next
            </button>

          </div>

        </div>

      )}

    </section>
  );
}
