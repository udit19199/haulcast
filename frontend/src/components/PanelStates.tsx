import { useEffect, useState } from "react";
import { DEMO_LOADS, type DemoLoad } from "../lib/demo";
import { formatLoad } from "../lib/format";
import { LEVELS } from "../lib/levels";

const SLOW_S = 15;

function useElapsed(): number {
  const [elapsed, setElapsed] = useState(0);
  useEffect(() => {
    const started = Date.now();
    const timer = window.setInterval(
      () => setElapsed(Math.floor((Date.now() - started) / 1000)),
      1000,
    );
    return () => window.clearInterval(timer);
  }, []);
  return elapsed;
}

function Waking({ elapsed }: { elapsed: number }) {
  return (
    <>
      Still working. The server was idle and can take up to a minute to start.{" "}
      <span className="elapsed">{elapsed} s</span>
    </>
  );
}

export function RiskLegend() {
  return (
    <ul className="legend" aria-label="Risk levels">
      {LEVELS.map((info) => (
        <li key={info.name}>
          <span
            className="legend-dot"
            style={{ backgroundColor: info.color }}
            aria-hidden="true"
          />
          {info.name}
        </li>
      ))}
    </ul>
  );
}

export function ErrorBanner({
  message,
  hasPreviousPlan,
}: {
  message: string;
  /** Says the results below belong to the older plan the replan failed to replace. */
  hasPreviousPlan: boolean;
}) {
  return (
    <div className="error-banner" data-testid="error-banner" role="alert">
      <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
        <path
          d="M8 2.2 14.4 13H1.6L8 2.2Z"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.3"
          strokeLinejoin="round"
        />
        <path
          d="M8 6.2v3.1M8 11.3v.1"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeLinecap="round"
        />
      </svg>
      <div>
        <strong>Couldn’t plan this trip</strong>
        <p>{message}</p>
        {hasPreviousPlan && (
          <p className="error-previous">
            The results below are from the previous plan.
          </p>
        )}
      </div>
    </div>
  );
}

export function EmptyState({ onDemo }: { onDemo: () => void }) {
  return (
    <div className="empty">
      <p>Enter a trip to get the safest of three truck routes.</p>
      <div className="demo-callout">
        <button
          type="button"
          className="secondary-button"
          data-testid="demo-start"
          onClick={onDemo}
        >
          Run the storm demo
        </button>
      </div>
    </div>
  );
}

export function DemoBanner({
  loadLb,
  disabled,
  onLoad,
}: {
  loadLb: number;
  disabled: boolean;
  onLoad: (loadLb: DemoLoad) => void;
}) {
  return (
    <div className="demo-banner" data-testid="demo-banner">
      <p>
        <strong>Storm demo.</strong> Dallas to Chicago, not live weather.
      </p>
      <div
        className="segmented demo-loads"
        role="group"
        aria-label="Demo load"
      >
        {DEMO_LOADS.map((load) => (
          <button
            key={load}
            type="button"
            data-testid={`demo-load-${load}`}
            aria-pressed={loadLb === load}
            // aria-disabled, not disabled: a disabled button drops keyboard focus mid-replan.
            aria-disabled={disabled}
            onClick={() => {
              if (!disabled && load !== loadLb) {
                onLoad(load);
              }
            }}
          >
            {formatLoad(load)}
          </button>
        ))}
      </div>
    </div>
  );
}

export function LoadingState() {
  const elapsed = useElapsed();
  return (
    <div
      className="results-loading"
      data-testid="loading"
      role="status"
      aria-live="polite"
    >
      <span className="sr-only">Planning trip</span>
      <p className="loading-note">
        {elapsed >= SLOW_S ? (
          <Waking elapsed={elapsed} />
        ) : (
          "Getting routes and weather. This can take several seconds."
        )}
      </p>
      <div className="skeleton skeleton-bar" />
      <div className="skeleton skeleton-card" />
      <div className="skeleton skeleton-card" />
      <div className="skeleton skeleton-card" />
    </div>
  );
}

export function RefreshState() {
  const elapsed = useElapsed();
  return (
    <div
      className="refresh-state"
      data-testid="refreshing"
      role="status"
      aria-live="polite"
    >
      <span className="spinner" aria-hidden="true" />
      {elapsed >= SLOW_S ? <Waking elapsed={elapsed} /> : "Updating plan…"}
    </div>
  );
}
