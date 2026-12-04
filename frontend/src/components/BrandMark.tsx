/** GETMAN V1 - Reusable application brand mark. */

type Props = {
    subtitle?: string;
};

/** Visual branding only; never represents authentication. */
export default function BrandMark({ subtitle }: Props) {
    return (
        <div className="getman-brand">
            <span className="getman-brand-icon" aria-hidden="true">
                <svg viewBox="0 0 48 48" width="28" height="28"
                    fill="currentColor" focusable="false">
                    <path d="M24 8 C27 18 36 21 36 30 A12 12 0 0 1 12 30 C12 24 16 19 20 15 C19 22 23 24 25 24 C29 20 25 14 24 8Z" />
                </svg>
            </span>
            <span className="getman-brand-copy">
                <strong>GETMAN V1</strong>
                {subtitle && <small>{subtitle}</small>}
            </span>
        </div>
    );
}
