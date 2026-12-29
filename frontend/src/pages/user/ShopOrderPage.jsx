import { useEffect, useState } from "react";
import { useLocation, useParams } from "react-router-dom";
import { api, formatRequestError } from "@/lib/api";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { ShortCaps } from "@/components/tls/ShortCaps";
import { TransferLines, TransferQr } from "@/components/tls/InvoiceTransfer";
import { formatCents } from "@/lib/billing";
import { formatWhen } from "@/lib/datetime";

// Zusammenfassung einer eigenen Bestellung (#1714): Positionen, Beträge, Anschriften und die Überweisung mit
// Verwendungszweck und Zahlungsziel (14 Tage). Nach dem Bestellen kommt sie aus der Antwort, nach einem Reload vom Server.

function Address({ title, address, person }) {
  if (!address) return null;
  return (
    <div>
      <h3 className="tls-type-label text-white/60">{title}</h3>
      <p className="tls-type-body whitespace-pre-line">
        {[address[person], address.company, address.street, address.street2, `${address.zip || ""} ${address.city || ""}`.trim(), "Österreich"].filter(Boolean).join("\n")}
      </p>
    </div>
  );
}

function dueText(day) {
  if (!day) return "";
  // Ein Wiener Kalendertag („JJJJ-MM-TT“) - nie „heute“ oder „morgen“, das Zahlungsziel steht als Datum da.
  return formatWhen(day, { time: false, relative: false });
}

// Printful v2 meldet meist nur Versand- und Zustelltag; die voraussichtliche Zustellung steht nur da, wenn sie mitkommt.
function shipmentWhen(shipment) {
  if (shipment.delivered) return shipment.delivered_at ? `Zugestellt am ${dueText(shipment.delivered_at)}` : "Zugestellt";
  const parts = [];
  if (shipment.shipped_at) parts.push(`Verschickt am ${dueText(shipment.shipped_at)}`);
  if (shipment.estimated_delivery) parts.push(`voraussichtlich da am ${dueText(shipment.estimated_delivery)}`);
  return parts.join(", ") || "Unterwegs";
}

// Sendungen aus den Printful-Webhooks (#1720): Versanddienst, Sendungsnummer, Tracking-Link und voraussichtliche Zustellung.
function Shipments({ shipments }) {
  if (!shipments?.length) return null;
  return (
    <section aria-labelledby="order-shipments-title" data-testid="order-shipments">
      <h2 id="order-shipments-title" className="tls-type-heading">{shipments.length > 1 ? "Deine Sendungen" : "Deine Sendung"}</h2>
      <ul className="mt-2 space-y-3">
        {shipments.map((shipment, index) => (
          <li key={shipment.tracking_number || index} className="tls-type-body" data-testid={`order-shipment-${index}`}>
            <span>{[shipment.carrier, shipment.tracking_number].filter(Boolean).join(" · ") || `Paket ${index + 1}`}</span>
            <span className="block tls-type-small text-quiet" data-testid={`order-shipment-when-${index}`}>{shipmentWhen(shipment)}</span>
            {shipment.tracking_url ? (
              <a href={shipment.tracking_url} target="_blank" rel="noopener noreferrer"
                className="block tls-type-small text-brand underline" data-testid={`order-shipment-link-${index}`}>
                Sendung verfolgen
              </a>
            ) : null}
          </li>
        ))}
      </ul>
    </section>
  );
}

export default function ShopOrderPage() {
  const { orderId } = useParams();
  const location = useLocation();
  const [order, setOrder] = useState(location.state?.order || null);
  const [problem, setProblem] = useState("");

  useEffect(() => {
    if (order && order.id === orderId) return undefined;
    let live = true;
    api.get(`/shop/orders/mine/${encodeURIComponent(orderId)}`)
      .then(({ data }) => { if (live) setOrder(data); })
      .catch((exc) => { if (live) setProblem(exc?.response?.status === 404 ? "Diese Bestellung gibt es nicht." : formatRequestError(exc, "Die Bestellung lässt sich gerade nicht laden.")); });
    return () => { live = false; };
  }, [orderId, order]);

  const payment = order?.payment;
  return (
    <PublicLayout>
      <main className="tls-container tls-section" data-testid="shop-order">
        <div className="max-w-3xl">
          <span className="tls-type-label text-brand">Vereinsshop</span>
          <h1 className="tls-type-title mt-2"><ShortCaps>Danke für deine Bestellung</ShortCaps></h1>
          {problem ? <p role="alert" className="mt-6 tls-type-body text-warn">{problem}</p> : null}
          {!order && !problem ? <p className="mt-6 tls-type-body text-white/60">Lade die Bestellung …</p> : null}
          {order ? (
            <div className="mt-6 space-y-8">
              {order.queries?.length ? (
                // Rückfragen des Vereins (#1722): was noch fehlt - die Mail und die Meldung verlinken hierher.
                <section aria-labelledby="order-query-title" className="border border-warn/40 bg-warn/10 rounded-sm p-5" data-testid="order-queries">
                  <h2 id="order-query-title" className="tls-type-heading">Rückfrage vom Verein</h2>
                  <ul className="mt-2 space-y-2">
                    {order.queries.map((query) => (
                      <li key={query.topic} className="tls-type-body" data-testid={`order-query-${query.topic}`}>
                        <strong>{query.label}</strong> – {query.text}
                      </li>
                    ))}
                  </ul>
                </section>
              ) : null}
              <Shipments shipments={order.shipments} />
              <section aria-labelledby="order-pay-title" className="border border-brand/25 bg-[#121212] rounded-sm p-5" data-testid="order-payment">
                <h2 id="order-pay-title" className="tls-type-heading">Jetzt überweisen</h2>
                <p className="mt-2 tls-type-body">
                  Betrag <strong data-testid="order-amount">{formatCents(payment.amount_cents)}</strong>, Verwendungszweck{" "}
                  <strong data-testid="order-reference">{payment.reference}</strong>, zahlbar bis{" "}
                  <strong data-testid="order-due">{dueText(payment.due_date)}</strong> ({payment.due_days} Tage).
                </p>
                {payment.transfer ? (
                  <>
                    <TransferLines invoiceKey={order.id} transfer={payment.transfer} />
                    <TransferQr invoiceKey={order.id} transfer={payment.transfer} />
                  </>
                ) : <p className="mt-2 tls-type-small text-quiet" data-testid="order-bank-note">{payment.bank_note}</p>}
                <p className="mt-3 tls-type-small text-warn" data-testid="order-shipping-note">{payment.note}</p>
              </section>

              <section aria-labelledby="order-items-title">
                <h2 id="order-items-title" className="tls-type-heading">Deine Artikel</h2>
                <ul className="divide-y divide-white/10" data-testid="order-items">
                  {order.items.map((item) => (
                    <li key={item.position} className="flex justify-between gap-4 py-3 tls-type-body">
                      <span>{item.quantity} × {item.product_title} <span className="text-quiet">{item.variant_display || item.variant_label}{item.gamertag ? ` · „${item.gamertag}“` : ""}</span></span>
                      <span className="whitespace-nowrap">{formatCents(item.line_total_cents)}</span>
                    </li>
                  ))}
                </ul>
                <dl className="mt-2 space-y-1 tls-type-body">
                  {order.amounts.markup_cents ? <div className="flex justify-between"><dt>Vereinsaufschlag</dt><dd>{formatCents(order.amounts.markup_cents)}</dd></div> : null}
                  <div className="flex justify-between"><dt>Versand</dt><dd>{formatCents(order.amounts.shipping_cents)}</dd></div>
                  <div className="flex justify-between font-bold"><dt>Gesamt</dt><dd data-testid="order-total">{formatCents(order.amounts.total_cents)}</dd></div>
                </dl>
              </section>

              <section aria-labelledby="order-address-title" className="grid gap-6 sm:grid-cols-2">
                <h2 id="order-address-title" className="sr-only">Anschriften</h2>
                <Address title="Rechnung an" address={order.billing_address} person="name" />
                <Address title="Lieferung an" address={order.shipping_address} person="recipient" />
              </section>
              <p className="tls-type-small text-quiet">Stand: {order.status_label}</p>
            </div>
          ) : null}
        </div>
      </main>
    </PublicLayout>
  );
}
