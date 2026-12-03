import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { MemoryRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppProvider, useApp } from "./app";
import { CalendarPage, CompaniesPage, CompanyPage, DashboardPage, MorePage, ReceiptsPage, RequestsPage } from "./pages/Admin";
import { CompanyHome, NewOrder, ServicesPage } from "./pages/Company";
import { Blocked, Login, OutsideTelegram, RequestAccess, Welcome } from "./pages/Guest";
import { OrderDetail, OrdersPage } from "./pages/Orders";
import { SettingsPage } from "./pages/Settings";
import { AdminProductsPage, CartPage, ShopPage } from "./pages/Shop";
import "./styles.css";
import { initTelegram, startPath } from "./tg";

initTelegram();

function Routed() {
  const { me } = useApp();
  if (!me) return null;

  if (me.role === "blocked") return <Blocked />;

  if (me.role === "guest") {
    return (
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/request" element={<RequestAccess />} />
        <Route path="*" element={<Welcome />} />
      </Routes>
    );
  }

  const common = (
    <>
      <Route path="/orders" element={<OrdersPage />} />
      <Route path="/orders/:id" element={<OrderDetail />} />
      <Route path="/calendar" element={<CalendarPage />} />
      <Route path="/settings" element={<SettingsPage />} />
    </>
  );

  if (me.role === "main_admin") {
    return (
      <Routes>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/companies" element={<CompaniesPage />} />
        <Route path="/companies/:id" element={<CompanyPage />} />
        <Route path="/receipts" element={<ReceiptsPage />} />
        <Route path="/requests" element={<RequestsPage />} />
        <Route path="/more" element={<MorePage />} />
        <Route path="/shop" element={<AdminProductsPage />} />
        {common}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    );
  }

  return (
    <Routes>
      <Route path="/" element={<CompanyHome />} />
      <Route path="/services" element={<ServicesPage />} />
      <Route path="/order/:id" element={<NewOrder />} />
      <Route path="/shop" element={<ShopPage />} />
      <Route path="/cart" element={<CartPage />} />
      {common}
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <MemoryRouter initialEntries={[startPath()]}>
      <AppProvider fallback={(s) => <OutsideTelegram {...s} />}>
        <Routed />
      </AppProvider>
    </MemoryRouter>
  </StrictMode>,
);
