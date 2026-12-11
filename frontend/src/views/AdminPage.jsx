"use client";
import React, { useEffect, useState } from "react";
import { apiRequest } from "../api";

export default function AdminPage() {
  const [users, setUsers] = useState([]);
  const [logs, setLogs] = useState([]);
  const [error, setError] = useState("");
  const [form, setForm] = useState({
    full_name: "",
    email: "",
    password: "",
    role_name: "Employee",
    department: "General",
  });

  async function loadAll() {
    setError("");
    try {
      const [u, l] = await Promise.all([
        apiRequest("/api/admin/users"),
        apiRequest("/api/admin/audit-logs?limit=50"),
      ]);
      setUsers(u);
      setLogs(l);
    } catch (err) {
      setError(err.message);
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  async function handleCreateUser(e) {
    e.preventDefault();
    setError("");
    try {
      await apiRequest("/api/admin/users", {
        method: "POST",
        body: JSON.stringify(form),
      });
      setForm({ full_name: "", email: "", password: "", role_name: "Employee", department: "General" });
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function toggleActive(u) {
    setError("");
    try {
      await apiRequest(`/api/admin/users/${u.id}`, {
        method: "PATCH",
        body: JSON.stringify({ is_active: !u.is_active }),
      });
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      {error && <div className="alert-error">{error}</div>}

      <form className="card" onSubmit={handleCreateUser}>
        <h3 style={{ marginTop: 0 }}>Create New User</h3>
        <div className="form-grid">
          <div className="field">
            <label>Full Name</label>
            <input className="input" required value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
          </div>
          <div className="field">
            <label>Email</label>
            <input className="input" type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
          </div>
          <div className="field">
            <label>Password (min 8 chars)</label>
            <input className="input" type="password" minLength={8} required value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
          </div>
          <div className="field">
            <label>Role</label>
            <select className="select" value={form.role_name} onChange={(e) => setForm({ ...form, role_name: e.target.value })}>
              <option value="Employee">Employee</option>
              <option value="Support Engineer">Support Engineer</option>
              <option value="Administrator">Administrator</option>
            </select>
          </div>
          <div className="field">
            <label>Department</label>
            <input className="input" required value={form.department} onChange={(e) => setForm({ ...form, department: e.target.value })} />
          </div>
        </div>
        <button type="submit" className="btn btn-primary">Create User</button>
      </form>

      <div className="card">
        <h3 style={{ marginTop: 0 }}>Users & Roles</h3>
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Name</th><th>Email</th><th>Role</th><th>Department</th><th>Status</th><th>Action</th></tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id}>
                  <td>{u.full_name}</td>
                  <td>{u.email}</td>
                  <td>{u.role}</td>
                  <td>{u.department}</td>
                  <td>{u.is_active ? "Active" : "Disabled"}</td>
                  <td>
                    <button type="button" className="btn" onClick={() => toggleActive(u)}>
                      {u.is_active ? "Disable" : "Enable"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="card">
        <h3 style={{ marginTop: 0 }}>Security & Activity Audit Logs</h3>
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Time</th><th>Actor</th><th>Action</th><th>Resource</th><th>Status</th><th>Detail</th></tr>
            </thead>
            <tbody>
              {logs.map((l) => (
                <tr key={l.id}>
                  <td>{new Date(l.created_at).toLocaleString()}</td>
                  <td>{l.actor_email}</td>
                  <td><code>{l.action}</code></td>
                  <td>{l.resource_type}:{l.resource_id}</td>
                  <td>{l.status}</td>
                  <td>{l.detail}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
