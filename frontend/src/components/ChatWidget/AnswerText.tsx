import { Fragment } from "react";

/** Renders the small Markdown subset the assistant uses: **bold**, "- " lists and tables. Never HTML. */
export default function AnswerText({ text }: { text: string }) {
  const blocks: string[][] = [];
  for (const line of text.split("\n")) {
    const last = blocks.at(-1);
    if (last && isTable(line) === isTable(last[0])) last.push(line);
    else blocks.push([line]);
  }
  return (
    <div className="space-y-2">
      {blocks.map((lines, i) =>
        isTable(lines[0]) ? (
          <AnswerTable key={i} lines={lines} />
        ) : (
          <p key={i} className="whitespace-pre-wrap empty:hidden">
            <Bold text={lines.join("\n").trim().replace(/^- /gm, "• ")} />
          </p>
        ),
      )}
    </div>
  );
}

const isTable = (line: string) => line.startsWith("|");
const cells = (line: string) =>
  line
    .slice(1, line.trimEnd().lastIndexOf("|"))
    .split("|")
    .map((c) => c.trim());

function AnswerTable({ lines }: { lines: string[] }) {
  const [head, , ...body] = lines.map(cells);
  const numeric = (value: string) => /^[₹\-\d][\d,.\s%]*$/.test(value);
  return (
    <div className="overflow-x-auto rounded border border-slate-200 bg-white">
      <table className="w-full text-xs">
        <thead className="bg-slate-50 text-left text-slate-600">
          <tr>
            {head.map((h, i) => (
              <th
                key={i}
                className={`px-2 py-1.5 font-medium ${numeric(body[0]?.[i] ?? "") ? "text-right" : ""}`}
              >
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {body.map((row, i) => (
            <tr key={i}>
              {row.map((value, j) => (
                <td key={j} className={`px-2 py-1.5 ${numeric(value) ? "text-right tabular-nums" : ""}`}>
                  <Bold text={value} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Bold({ text }: { text: string }) {
  return (
    <>
      {text.split("**").map((part, i) => (
        <Fragment key={i}>{i % 2 ? <strong>{part}</strong> : part}</Fragment>
      ))}
    </>
  );
}
