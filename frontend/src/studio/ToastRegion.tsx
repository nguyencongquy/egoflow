import { useEffect, useState } from "react";
import { createPortal } from "react-dom";

interface Toast {
  id: number;
  message: string;
  kind: string;
}

export function ToastRegion({ editing }: { editing: boolean }) {
  const [items, setItems] = useState<Toast[]>([]);
  useEffect(() => {
    const timers = new Set<number>();
    function receive(event: Event) {
      const { message, kind } = (event as CustomEvent<Toast>).detail;
      const id = window.setTimeout(() => {
        timers.delete(id);
        setItems((current) => current.filter((item) => item.id !== id));
      }, 3600);
      timers.add(id);
      setItems((current) => [...current, { id, message, kind }]);
    }
    window.addEventListener("egoflow-toast", receive);
    return () => {
      window.removeEventListener("egoflow-toast", receive);
      timers.forEach((id) => window.clearTimeout(id));
    };
  }, []);
  const region = (
    <div id="toast-region" className="toast-region" aria-live="polite" aria-atomic="true">
      {items.map((item) => (
        <div key={item.id} className="toast" data-kind={item.kind}>
          {item.message}
        </div>
      ))}
    </div>
  );
  const grid = editing && document.getElementById("workspace-grid");
  return grid ? createPortal(region, grid) : region;
}
