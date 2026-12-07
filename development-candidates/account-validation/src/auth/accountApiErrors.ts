export function accountApiError(status: number): string {
    switch (status) {
        case 400:
            return "Invalid account request.";

        case 401:
            return "Your session has expired. Please sign in again.";

        case 403:
            return "You are not authorized to perform this operation.";

        case 404:
            return "The requested account or operation is unavailable.";

        case 405:
            return "This account operation is unavailable.";

        case 409:
            return "Account information already exists or conflicts with the current status.";

        case 422:
            return "Check the entered account information.";

        case 429:
            return "Too many requests. Please try again later.";

        case 500:
            return "Account operation failed. Verify account status before retrying.";

        case 502:
        case 503:
        case 504:
            return "Account operation could not be confirmed. Verify account status before retrying.";

        default:
            return "Account operation could not be completed. Verify account status before retrying.";
    }
}
