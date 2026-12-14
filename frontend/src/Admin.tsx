import { useEffect, useState } from "react";
import { api } from "./api";
import type { User } from "./types";

interface AdminUser extends User { is_active: boolean }

export default function Admin({ onClose }: { onClose: () => void }) {
  const [users, setUsers] = useState<AdminUser[]>([]);
  const load = () => api<AdminUser[]>("GET", "/api/admin/users").then(setUsers);
  useEffect(() => { load(); }, []);
  const patch = (id: number, body: object) => api("PATCH", `/api/admin/users/${id}`, body).then(load);

  return (
    <div className="admin">
      <div className="admin-head">
        <h2>Пользователи</h2>
        <button onClick={onClose}>Закрыть</button>
      </div>
      <table>
        <thead>
          <tr><th>Адрес</th><th>Роль</th><th>Лимит задач</th><th>Доступ</th></tr>
        </thead>
        <tbody>
          {users.map((u) => (
            <tr key={u.id}>
              <td>{u.email}</td>
              <td>
                <select value={u.role} onChange={(e) => patch(u.id, { role: e.target.value })}>
                  <option value="user">пользователь</option>
                  <option value="admin">администратор</option>
                </select>
              </td>
              <td>
                <input type="number" min={0} max={50} defaultValue={u.max_running}
                       onBlur={(e) => patch(u.id, { max_running: Number(e.target.value) })} />
              </td>
              <td>
                <button onClick={() => patch(u.id, { is_active: !u.is_active })}>
                  {u.is_active ? "Заблокировать" : "Разблокировать"}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
