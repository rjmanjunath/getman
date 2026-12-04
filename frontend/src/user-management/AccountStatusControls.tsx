import {
  useRef,
  useState,
} from "react";

import type {
  AccountRole,
} from "./accountTypes";

import {
  availableStatusOperations,
  requestAccountStatus,
} from "./accountStatus";

import type {
  AccountStatusOperation,
} from "./accountStatus";

type Props = {
  role: AccountRole;
  userId: string;
  status: string;
  onChanged: () => void;
};

const labels: Record<AccountStatusOperation, string> = {
  SUSPEND: "Suspend",
  DISABLE: "Disable",
  REACTIVATE: "Reactivate",
};

export function AccountStatusControls({
  role,
  userId,
  status,
  onChanged,
}: Props) {
  const [operation, setOperation] =
    useState<AccountStatusOperation | null>(null);

  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const lock = useRef(false);

  const actions = availableStatusOperations(status);

  // Operational roles remain unavailable until
  // shared task-operation locking is verified.
  const integrationReady =
    role === "ADMIN" || role === "SUBADMIN";

  async function submit() {
    if (
      !operation ||
      lock.current ||
      !integrationReady ||
      !actions.includes(operation) ||
      !reason.trim()
    ) {
      return;
    }

    lock.current = true;
    setBusy(true);
    setError("");

    try {
      await requestAccountStatus(
        role,
        userId,
        operation,
        reason,
      );

      setOperation(null);
      setReason("");
      onChanged();

    } catch {
      setError(
        "Operation failed or its outcome is uncertain. " +
        "Refresh account status before trying again."
      );

      setOperation(null);

    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  if (actions.length === 0) {
    return null;
  }

  return (
    <div className="gum-status-controls">
      {!operation && actions.map(action => (
        <button
          key={action}
          type="button"
          disabled={busy || !integrationReady}
          onClick={() => {
            setError("");
            setReason("");
            setOperation(action);
          }}
        >
          {labels[action]}
        </button>
      ))}

      {operation && (
        <div className="gum-status-confirmation">
          <strong>
            Confirm {labels[operation]}
          </strong>

          <label>
            Reason
            <textarea
              value={reason}
              maxLength={1000}
              disabled={busy}
              onChange={event =>
                setReason(event.target.value)
              }
              required
            />
          </label>

          <button
            type="button"
            disabled={busy || !reason.trim()}
            onClick={() => void submit()}
          >
            {busy ? "Processing..." : "Confirm"}
          </button>

          <button
            type="button"
            disabled={busy}
            onClick={() => {
              setOperation(null);
              setReason("");
            }}
          >
            Cancel
          </button>
        </div>
      )}

      {error && (
        <div role="alert">{error}</div>
      )}
    </div>
  );
}
