import { useReport } from "./data/useReport";
import { VisibilityChart } from "./features/visibility/VisibilityChart";
import { Scoreboard } from "./features/scoreboard/Scoreboard";
import { LiftChart } from "./features/lift/LiftChart";
import { Claims } from "./features/claims/Claims";
import "./app.css";

export default function App() {
  const { state, reload } = useReport();
  return (
    <main className="page">
      <header className="masthead">
        <h1>How visible is a brand in AI answers?</h1>
        <p className="lede">Answers are random, engines change without notice, and some questions matter far more than others. These are numbers that say how sure they are.</p>
      </header>
      {state.status === "loading" && (
        <div className="skeleton" role="status" aria-label="Loading results">
          <div />
          <div />
        </div>
      )}
      {state.status === "error" && (
        <div className="error" role="alert">
          <p>The results could not be loaded. {state.message}</p>
          <button onClick={reload}>Try again</button>
        </div>
      )}
      {state.status === "ready" && (
        <>
          <VisibilityChart report={state.report} />
          <div className="pair">
            <Scoreboard summary={state.report.summary} />
            <LiftChart report={state.report} />
          </div>
          <Claims claims={state.report.claims} />
        </>
      )}
    </main>
  );
}
