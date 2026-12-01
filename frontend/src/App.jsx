import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

const Placeholder = ({ title }) => <div style={{ padding: 24 }}>{title}</div>;

function PrivateRoute({ children }) {
  const token = localStorage.getItem("access_token");
  if (!token) {
    return <Navigate to="/login" replace />;
  }
  return children;
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<Placeholder title="LoginPage (FE-1)" />} />
        <Route path="/register" element={<Placeholder title="RegisterPage (FE-1)" />} />

        <Route
          path="/"
          element={
            <PrivateRoute>
              <Placeholder title="FeedPage (FE-3)" />
            </PrivateRoute>
          }
        />
        <Route
          path="/sources"
          element={
            <PrivateRoute>
              <Placeholder title="SourcesPage (FE-5)" />
            </PrivateRoute>
          }
        />
        <Route
          path="/posts/new"
          element={
            <PrivateRoute>
              <Placeholder title="PostEditorPage — создание (FE-6)" />
            </PrivateRoute>
          }
        />
        <Route
          path="/posts/:id/edit"
          element={
            <PrivateRoute>
              <Placeholder title="PostEditorPage — редактирование (FE-6)" />
            </PrivateRoute>
          }
        />
        <Route
          path="/hidden"
          element={
            <PrivateRoute>
              <Placeholder title="HiddenNewsPage (FE-4)" />
            </PrivateRoute>
          }
        />

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}