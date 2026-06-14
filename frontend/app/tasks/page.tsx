"use client";

import { useEffect, useState } from "react";

type Priority = "HIGH" | "MEDIUM" | "LOW";
type Status = "TODO" | "IN_PROGRESS" | "DONE";

interface Task {
  id: string;
  title: string;
  description: string;
  priority: Priority;
  status: Status;
  dueDate: string;
  createdAt: string;
}

const PRIORITY_STYLES: Record<Priority, string> = {
  HIGH: "bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-400",
  MEDIUM: "bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-400",
  LOW: "bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-400",
};

const PRIORITY_LABELS: Record<Priority, string> = {
  HIGH: "Tinggi",
  MEDIUM: "Sedang",
  LOW: "Rendah",
};

const STATUS_STYLES: Record<Status, string> = {
  TODO: "bg-gray-100 text-gray-600 dark:bg-gray-700 dark:text-gray-300",
  IN_PROGRESS: "bg-blue-100 text-blue-700 dark:bg-blue-900/40 dark:text-blue-400",
  DONE: "bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-400",
};

const STATUS_LABELS: Record<Status, string> = {
  TODO: "Belum Mulai",
  IN_PROGRESS: "Sedang Berjalan",
  DONE: "Selesai",
};

const STORAGE_KEY = "dss_tasks";

function loadTasks(): Task[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as Task[]) : [];
  } catch {
    return [];
  }
}

function saveTasks(tasks: Task[]) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(tasks));
}

// ── Add Task Modal ─────────────────────────────────────────────────────────────

interface AddTaskModalProps {
  onClose: () => void;
  onAdd: (task: Task) => void;
}

function AddTaskModal({ onClose, onAdd }: AddTaskModalProps) {
  const [form, setForm] = useState({
    title: "",
    description: "",
    priority: "MEDIUM" as Priority,
    dueDate: "",
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.title.trim()) return;
    const task: Task = {
      id: crypto.randomUUID(),
      title: form.title.trim(),
      description: form.description.trim(),
      priority: form.priority,
      status: "TODO",
      dueDate: form.dueDate,
      createdAt: new Date().toISOString(),
    };
    onAdd(task);
    onClose();
  };

  const inputCls = "w-full border border-gray-200 dark:border-gray-600 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-400 dark:placeholder-gray-500";

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={onClose}>
      <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-2xl w-full max-w-md" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100 dark:border-gray-700">
          <h2 className="text-base font-semibold text-gray-900 dark:text-gray-100">Tambah Tugas Baru</h2>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-200">
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        <form onSubmit={handleSubmit} className="px-6 py-5 space-y-4">
          <div>
            <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Judul Tugas *</label>
            <input autoFocus type="text" value={form.title}
              onChange={(e) => setForm((f) => ({ ...f, title: e.target.value }))}
              placeholder="e.g. Order stok Panci 24cm" className={inputCls} required />
          </div>

          <div>
            <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Deskripsi</label>
            <textarea value={form.description}
              onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))}
              placeholder="Detail tugas (opsional)..." rows={3}
              className={`${inputCls} resize-none`} />
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Prioritas</label>
              <select value={form.priority}
                onChange={(e) => setForm((f) => ({ ...f, priority: e.target.value as Priority }))}
                className={inputCls}>
                <option value="HIGH">Tinggi</option>
                <option value="MEDIUM">Sedang</option>
                <option value="LOW">Rendah</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Tenggat Waktu</label>
              <input type="date" value={form.dueDate}
                onChange={(e) => setForm((f) => ({ ...f, dueDate: e.target.value }))}
                className={inputCls} />
            </div>
          </div>

          <div className="flex justify-end gap-3 pt-1">
            <button type="button" onClick={onClose}
              className="px-4 py-2 text-sm text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-600 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors">
              Batal
            </button>
            <button type="submit"
              className="px-5 py-2 text-sm bg-blue-600 hover:bg-blue-700 text-white rounded-lg font-medium transition-colors">
              Simpan
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ── Task Card ──────────────────────────────────────────────────────────────────

interface TaskCardProps {
  task: Task;
  onStatusChange: (id: string, status: Status) => void;
  onDelete: (id: string) => void;
}

function TaskCard({ task, onStatusChange, onDelete }: TaskCardProps) {
  const isOverdue =
    task.dueDate && task.status !== "DONE" && new Date(task.dueDate) < new Date();

  return (
    <div className={`bg-white dark:bg-gray-800 rounded-xl border shadow-sm p-4 space-y-3 ${
      task.status === "DONE" ? "opacity-60" : ""
    } ${isOverdue ? "border-red-200 dark:border-red-800" : "border-gray-100 dark:border-gray-700"}`}>
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-start gap-2.5">
          <button
            onClick={() => onStatusChange(task.id, task.status === "DONE" ? "TODO" : "DONE")}
            className={`mt-0.5 rounded border-2 flex items-center justify-center flex-shrink-0 transition-colors ${
              task.status === "DONE"
                ? "bg-emerald-500 border-emerald-500"
                : "border-gray-300 dark:border-gray-600 hover:border-emerald-400"
            }`}
            style={{ width: "18px", height: "18px" }}
          >
            {task.status === "DONE" && (
              <svg className="w-2.5 h-2.5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={3} d="M5 13l4 4L19 7" />
              </svg>
            )}
          </button>
          <div className="min-w-0">
            <p className={`text-sm font-semibold ${task.status === "DONE" ? "line-through text-gray-400 dark:text-gray-500" : "text-gray-800 dark:text-gray-200"}`}>
              {task.title}
            </p>
            {task.description && (
              <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5 leading-relaxed">{task.description}</p>
            )}
          </div>
        </div>
        <button onClick={() => onDelete(task.id)}
          className="text-gray-300 dark:text-gray-600 hover:text-red-400 transition-colors flex-shrink-0">
          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
              d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
          </svg>
        </button>
      </div>

      <div className="flex items-center gap-2 flex-wrap">
        <span className={`text-xs px-2 py-0.5 rounded font-semibold ${PRIORITY_STYLES[task.priority]}`}>
          {PRIORITY_LABELS[task.priority]}
        </span>
        <select value={task.status}
          onChange={(e) => onStatusChange(task.id, e.target.value as Status)}
          className={`text-xs px-2 py-0.5 rounded font-semibold border-0 outline-none cursor-pointer ${STATUS_STYLES[task.status]}`}>
          <option value="TODO">Belum Mulai</option>
          <option value="IN_PROGRESS">Sedang Berjalan</option>
          <option value="DONE">Selesai</option>
        </select>
        {task.dueDate && (
          <span className={`text-xs ml-auto ${isOverdue ? "text-red-500 font-semibold" : "text-gray-400 dark:text-gray-500"}`}>
            {isOverdue ? "Terlambat · " : ""}
            {new Date(task.dueDate).toLocaleDateString("id-ID", { day: "numeric", month: "short", year: "numeric" })}
          </span>
        )}
      </div>
    </div>
  );
}

// ── Main Page ──────────────────────────────────────────────────────────────────

export default function TasksPage() {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [showModal, setShowModal] = useState(false);
  const [filterStatus, setFilterStatus] = useState<Status | "all">("all");

  useEffect(() => {
    setTasks(loadTasks());
  }, []);

  const persist = (updated: Task[]) => {
    setTasks(updated);
    saveTasks(updated);
  };

  const addTask = (task: Task) => persist([task, ...tasks]);
  const updateStatus = (id: string, status: Status) =>
    persist(tasks.map((t) => (t.id === id ? { ...t, status } : t)));
  const deleteTask = (id: string) =>
    persist(tasks.filter((t) => t.id !== id));

  const filtered = filterStatus === "all" ? tasks : tasks.filter((t) => t.status === filterStatus);

  const counts = {
    all: tasks.length,
    TODO: tasks.filter((t) => t.status === "TODO").length,
    IN_PROGRESS: tasks.filter((t) => t.status === "IN_PROGRESS").length,
    DONE: tasks.filter((t) => t.status === "DONE").length,
  };

  return (
    <div className="min-h-full">
      <div className="bg-white dark:bg-gray-800 border-b border-gray-200 dark:border-gray-700 px-6 py-4 flex items-center justify-between sticky top-0 z-10">
        <h1 className="text-lg font-bold text-gray-900 dark:text-gray-100">Tasks</h1>
        <button onClick={() => setShowModal(true)}
          className="flex items-center gap-2 text-sm bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded-lg font-medium transition-colors">
          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
          </svg>
          Tambah Tugas
        </button>
      </div>

      <div className="px-6 py-6 space-y-5">
        <div className="flex items-center gap-2 flex-wrap">
          {(["all", "TODO", "IN_PROGRESS", "DONE"] as const).map((s) => (
            <button key={s} onClick={() => setFilterStatus(s)}
              className={`flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg transition-colors ${
                filterStatus === s
                  ? "bg-blue-600 text-white"
                  : "bg-white dark:bg-gray-700 border border-gray-200 dark:border-gray-600 text-gray-500 dark:text-gray-400 hover:bg-gray-50 dark:hover:bg-gray-600"
              }`}>
              {s === "all" ? "Semua" : STATUS_LABELS[s]}
              <span className={`text-xs rounded-full px-1.5 ${
                filterStatus === s ? "bg-blue-500" : "bg-gray-100 dark:bg-gray-600 text-gray-500 dark:text-gray-400"
              }`}>
                {counts[s]}
              </span>
            </button>
          ))}
        </div>

        {filtered.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-48 text-gray-400 dark:text-gray-500 gap-2">
            <svg className="w-10 h-10 text-gray-200 dark:text-gray-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5}
                d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2" />
            </svg>
            <p className="text-sm">Belum ada tugas. Klik &quot;Tambah Tugas&quot; untuk mulai.</p>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
            {filtered.map((task) => (
              <TaskCard key={task.id} task={task} onStatusChange={updateStatus} onDelete={deleteTask} />
            ))}
          </div>
        )}
      </div>

      {showModal && (
        <AddTaskModal onClose={() => setShowModal(false)} onAdd={addTask} />
      )}
    </div>
  );
}
