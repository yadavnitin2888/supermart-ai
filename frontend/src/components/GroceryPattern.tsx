import { ICONS, type IconName } from "./icons";

// Where each icon sits inside one 260x260 repeating tile: [icon, x, y, rotation].
const LAYOUT: [IconName, number, number, number][] = [
  ["cart", 20, 24, -12],
  ["apple", 150, 10, 14],
  ["milk", 95, 95, -6],
  ["carrot", 205, 120, 20],
  ["bag", 18, 160, 8],
  ["tag", 140, 190, -18],
];

/**
 * Green gradient with a faint repeating pattern of grocery icons.
 * `subtle` is the quieter version behind working pages, where tables and forms must stay easy to read.
 */
export default function GroceryPattern({ subtle = false }: { subtle?: boolean }) {
  const id = subtle ? "grocery-pattern-subtle" : "grocery-pattern";
  return (
    <div aria-hidden className="pointer-events-none absolute inset-0 overflow-hidden">
      <div
        className={`absolute inset-0 bg-gradient-to-br ${
          subtle ? "from-emerald-50 via-slate-50 to-lime-50/60" : "from-emerald-50 via-teal-50 to-green-100"
        }`}
      />
      <div
        className={`absolute -top-32 -left-32 h-96 w-96 rounded-full blur-3xl ${subtle ? "bg-teal-200/25" : "bg-teal-300/30"}`}
      />
      <div
        className={`absolute -right-24 -bottom-40 h-[28rem] w-[28rem] rounded-full blur-3xl ${
          subtle ? "bg-lime-200/25" : "bg-emerald-300/30"
        }`}
      />
      <svg className={`absolute inset-0 h-full w-full ${subtle ? "text-teal-700/[0.06]" : "text-teal-700/15"}`}>
        <defs>
          <pattern id={id} width="260" height="260" patternUnits="userSpaceOnUse">
            {LAYOUT.map(([name, x, y, rot]) => (
              <g
                key={name}
                transform={`translate(${x} ${y}) rotate(${rot} 18 18) scale(1.5)`}
                fill="none"
                stroke="currentColor"
                strokeWidth={1.6}
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                {ICONS[name]}
              </g>
            ))}
          </pattern>
        </defs>
        <rect width="100%" height="100%" fill={`url(#${id})`} />
      </svg>
    </div>
  );
}
