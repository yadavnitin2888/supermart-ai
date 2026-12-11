import { useAuth } from "../auth/AuthContext";

/** Checkboxes for assigning a user to one or more stores. */
export default function StoreChecklist({
  selected,
  onChange,
}: {
  selected: number[];
  onChange: (ids: number[]) => void;
}) {
  const { me } = useAuth();
  return (
    <fieldset>
      <legend className="mb-1 text-sm font-medium text-slate-700">Stores</legend>
      {me?.stores.map((s) => (
        <label key={s.id} className="flex items-center gap-2 py-1 text-sm">
          <input
            type="checkbox"
            checked={selected.includes(s.id)}
            onChange={(e) =>
              onChange(e.target.checked ? [...selected, s.id] : selected.filter((id) => id !== s.id))
            }
          />
          {s.name}
        </label>
      ))}
    </fieldset>
  );
}
