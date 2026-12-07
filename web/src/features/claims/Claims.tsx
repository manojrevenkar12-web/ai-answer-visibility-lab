import type { Report } from "../../data/types";

export function Claims({ claims }: { claims: Report["claims"] }) {
  const held = claims.filter((c) => c.held).length;
  return (
    <section className="block" aria-labelledby="cl-title">
      <h2 id="cl-title">
        Claims: {held} of {claims.length} held
      </h2>
      <p className="muted">Written before the held-out run. The miss stays on the list.</p>
      <ul className="claims">
        {claims.map((c) => (
          <li key={c.id} className={c.held ? "claim held" : "claim missed"}>
            <span className="claim__mark">{c.held ? "Held" : "Missed"}</span>
            <span>{c.text}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
