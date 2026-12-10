import { useEffect, useState } from "react";
import { Navigate } from "react-router-dom";
import { api } from "@/lib/api";

function ProtectedRoute({ children }) {
  const userStr = localStorage.getItem("user");
  const [authState, setAuthState] = useState(userStr ? "checking" : "invalid");

  useEffect(() => {
    let active = true;
    if (!userStr) {
      setAuthState("invalid");
      return;
    }

    try {
      const parsed = JSON.parse(userStr);
      if (!parsed?.token) {
        localStorage.removeItem("user");
        localStorage.removeItem("isAuth");
        setAuthState("invalid");
        return;
      }
    } catch {
      localStorage.removeItem("user");
      localStorage.removeItem("isAuth");
      setAuthState("invalid");
      return;
    }

    api
      .get("/auth/me")
      .then(() => {
        if (active) setAuthState("valid");
      })
      .catch((err) => {
        const status = err?.response?.status;
        if (status === 401 || status === 404) {
          localStorage.removeItem("user");
          localStorage.removeItem("isAuth");
          if (active) setAuthState("invalid");
        } else if (active) {
          setAuthState("valid");
        }
      });

    return () => {
      active = false;
    };
  }, [userStr]);

  if (authState === "invalid") {
    return <Navigate to="/login" replace />;
  }

  if (authState === "checking") {
    return null;
  }

  return children;
}

export default ProtectedRoute;
