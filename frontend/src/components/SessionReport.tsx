import { Fragment, type ReactNode } from "react";
import { api } from "../lib/api";
import { useResource } from "../hooks/useResource";
import { EmptyState, ErrorState, LoadingRows } from "./StateViews";
import { EvaluationIcon } from "./icons";

/** Inline spans the report writer uses: bold, code and italics. */
const INLINE = /(\*\*[^*]+\*\*|`[^`]+`|_[^_]+_)/g;

function renderInline(text: string): ReactNode[] {
  return text
    .split(INLINE)
    .filter((part) => part !== "")
    .map((part, index) => {
      if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
        return <strong key={index}>{renderInline(part.slice(2, -2))}</strong>;
      }
      if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
        return (
          <code className="report-code" key={index}>
            {part.slice(1, -1)}
          </code>
        );
      }
      if (part.startsWith("_") && part.endsWith("_") && part.length > 2) {
        return <em key={index}>{part.slice(1, -1)}</em>;
      }
      return <Fragment key={index}>{part}</Fragment>;
    });
}

function splitRow(line: string): string[] {
  return line
    .trim()
    .replace(/^\|/, "")
    .replace(/\|$/, "")
    .split("|")
    .map((cell) => cell.trim());
}

/** A markdown table separator row: only pipes, dashes, colons and spaces. */
const TABLE_RULE = /^[|\s:-]+$/;
const isTableRule = (row: string) => TABLE_RULE.test(row) && row.includes("-");

/** The report is written server-side as markdown; this renders the subset it
 * actually emits (headings, tables, lists, quotes) so the page can show the
 * document instead of only offering it as a download. No HTML is injected. */
function renderMarkdown(markdown: string): ReactNode[] {
  const lines = markdown.split("\n");
  const blocks: ReactNode[] = [];
  let index = 0;

  while (index < lines.length) {
    const line = lines[index];
    const trimmed = line.trim();

    if (!trimmed) {
      index += 1;
      continue;
    }

    const heading = /^(#{1,3})\s+(.*)$/.exec(trimmed);
    if (heading) {
      const level = heading[1].length;
      const text = heading[2];
      const key = `h${index}`;
      if (level === 1) blocks.push(<h2 className="report-h1" key={key}>{renderInline(text)}</h2>);
      else if (level === 2) blocks.push(<h3 className="report-h2" key={key}>{renderInline(text)}</h3>);
      else blocks.push(<h4 className="report-h3" key={key}>{renderInline(text)}</h4>);
      index += 1;
      continue;
    }

    if (trimmed.startsWith("|")) {
      const rows: string[][] = [];
      while (index < lines.length && lines[index].trim().startsWith("|")) {
        const row = lines[index].trim();
        if (!isTableRule(row)) rows.push(splitRow(row));
        index += 1;
      }
      const [head, ...body] = rows;
      blocks.push(
        <div className="report-table-wrap" key={`t${index}`}>
          <table className="report-table">
            {head ? (
              <thead>
                <tr>
                  {head.map((cell, cellIndex) => (
                    <th scope="col" key={cellIndex}>
                      {renderInline(cell)}
                    </th>
                  ))}
                </tr>
              </thead>
            ) : null}
            <tbody>
              {body.map((row, rowIndex) => (
                <tr key={rowIndex}>
                  {row.map((cell, cellIndex) => (
                    <td key={cellIndex}>{renderInline(cell)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
      continue;
    }

    if (/^[-*]\s+/.test(trimmed)) {
      const items: string[] = [];
      while (index < lines.length && /^[-*]\s+/.test(lines[index].trim())) {
        items.push(lines[index].trim().replace(/^[-*]\s+/, ""));
        index += 1;
      }
      blocks.push(
        <ul className="report-list" key={`l${index}`}>
          {items.map((item, itemIndex) => (
            <li key={itemIndex}>{renderInline(item)}</li>
          ))}
        </ul>,
      );
      continue;
    }

    if (/^(-{3,}|\*{3,})$/.test(trimmed)) {
      blocks.push(<hr className="report-rule" key={`r${index}`} />);
      index += 1;
      continue;
    }

    const paragraph: string[] = [];
    while (index < lines.length) {
      const next = lines[index].trim();
      if (!next || /^(#{1,3}\s|\||[-*]\s)/.test(next)) break;
      paragraph.push(next);
      index += 1;
    }
    blocks.push(
      <p className="report-p" key={`p${index}`}>
        {renderInline(paragraph.join(" "))}
      </p>,
    );
  }

  return blocks;
}

/** The full session report, rendered from the API's own markdown document. */
export function SessionReport({ sessionId }: { sessionId: string }) {
  const report = useResource(
    (signal) => api.sessionReport(sessionId, signal),
    { key: sessionId, enabled: Boolean(sessionId) },
  );

  if (!sessionId) {
    return (
      <EmptyState
        compact
        title="No session selected"
        body="The report is rendered from a persisted run; pick one above."
        glyph={<EvaluationIcon width={17} height={17} />}
      />
    );
  }

  if (report.status === "error") {
    return (
      <ErrorState
        error={report.error}
        onRetry={report.reload}
        title="Report unavailable"
        compact
      />
    );
  }

  if (!report.data) {
    return <LoadingRows rows={6} label="Rendering session report" />;
  }

  if (!report.data.trim()) {
    return (
      <EmptyState
        compact
        title="Empty report"
        body="The API returned an empty document for this session."
        glyph={<EvaluationIcon width={17} height={17} />}
      />
    );
  }

  return (
    <section className="session-report" aria-label="Session report">
      <div className="session-report__head">
        <span className="session-report__title">Run report</span>
        <span className="session-report__meta mono">
          {sessionId} · rendered from the API
        </span>
      </div>
      <div className="session-report__body">{renderMarkdown(report.data)}</div>
      <p className="session-report__foot mono">
        Same document as the markdown export · download it from Report exports.
      </p>
    </section>
  );
}
