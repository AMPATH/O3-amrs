/*
 * Copyright © 2021, Ozone HIS <info@ozone-his.com>
 *
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/.
 */
package com.ozonehis.eip.odoo.openmrs.processors;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.fasterxml.jackson.databind.JsonNode;
import com.ozonehis.eip.odoo.openmrs.client.OdooInventoryClient;
import com.ozonehis.eip.odoo.openmrs.processors.CommodityDispenseProcessor.Action;
import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import org.apache.camel.CamelExecutionException;
import org.apache.camel.Exchange;
import org.apache.camel.ProducerTemplate;
import org.apache.camel.impl.DefaultCamelContext;
import org.apache.camel.support.DefaultExchange;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

class CommodityDispenseProcessorTest {

    private static final String DISPENSE_UUID = "6f1c2a1e-0000-4000-8000-000000000001";

    private DefaultCamelContext context;

    private FakeInventoryClient odoo;

    private List<String> partnersEnsured;

    private CommodityDispenseProcessor processor;

    @BeforeEach
    void setUp() {
        context = new DefaultCamelContext();
        context.start();
        odoo = new FakeInventoryClient();
        partnersEnsured = new ArrayList<>();
        processor = new CommodityDispenseProcessor() {

            @Override
            void ensurePartnerForPatient(ProducerTemplate producerTemplate, String patientUuid) {
                partnersEnsured.add(patientUuid);
            }
        };
        processor.setOdooInventoryClient(odoo);
    }

    @AfterEach
    void tearDown() {
        context.stop();
    }

    // --- decide ---------------------------------------------------------------------------------

    @Test
    void completedDispenseTakesStock() {
        assertEquals(Action.DISPENSE, CommodityDispenseProcessor.decide("u", row("COMPLETED")));
        assertEquals(Action.DISPENSE, CommodityDispenseProcessor.decide("c", row("COMPLETED")));
    }

    @Test
    void pendingAndDeclinedDispensesMoveNoStock() {
        assertEquals(Action.SKIP, CommodityDispenseProcessor.decide("c", row("PENDING")));
        assertEquals(Action.SKIP, CommodityDispenseProcessor.decide("c", row("DECLINED")));
    }

    @Test
    void voidedDeletedOrMissingDispensesReverse() {
        Map<String, Object> voided = row("COMPLETED");
        voided.put("voided", 1);
        assertEquals(Action.REVERSE, CommodityDispenseProcessor.decide("u", voided));
        voided.put("voided", Boolean.TRUE);
        assertEquals(Action.REVERSE, CommodityDispenseProcessor.decide("u", voided));
        assertEquals(Action.REVERSE, CommodityDispenseProcessor.decide("d", row("COMPLETED")));
        assertEquals(Action.REVERSE, CommodityDispenseProcessor.decide("u", null));
    }

    // --- buildDispensePayload ---------------------------------------------------------------------

    @Test
    void buildPayloadFromTheRow() {
        var payload = CommodityDispenseProcessor.buildDispensePayload(DISPENSE_UUID, row("COMPLETED"));
        assertEquals("concept-rutf", payload.productUuid());
        assertEquals(4.0, payload.quantity());
        assertEquals("location-1", payload.companyExternalId());
        assertEquals("patient-1", payload.patientExternalId());
        assertEquals("LOT-A", payload.lotName());
        assertEquals("unit-sachet", payload.quantityUnitUuid());
    }

    @Test
    void buildPayloadLeavesAMissingBatchToOdoo() {
        Map<String, Object> row = row("COMPLETED");
        row.put("batch_number", " ");
        row.put("quantity_units_uuid", null);
        var payload = CommodityDispenseProcessor.buildDispensePayload(DISPENSE_UUID, row);
        assertNull(payload.lotName());
        assertNull(payload.quantityUnitUuid());
    }

    @Test
    void buildPayloadRejectsAMissingQuantityOrProduct() {
        Map<String, Object> noQuantity = row("COMPLETED");
        noQuantity.put("quantity", null);
        assertThrows(
                IllegalArgumentException.class,
                () -> CommodityDispenseProcessor.buildDispensePayload(DISPENSE_UUID, noQuantity));
        Map<String, Object> noConcept = row("COMPLETED");
        noConcept.remove("concept_uuid");
        assertThrows(
                IllegalArgumentException.class,
                () -> CommodityDispenseProcessor.buildDispensePayload(DISPENSE_UUID, noConcept));
    }

    // --- process ----------------------------------------------------------------------------------

    @Test
    void processDispensesACompletedRowKeyedByTheDispenseUuid() {
        processor.process(exchange("u", List.of(row("COMPLETED"))));

        assertEquals(List.of("patient-1"), partnersEnsured);
        assertEquals(
                List.of("dispense concept-rutf 4.0 location-1 " + DISPENSE_UUID + " patient-1 LOT-A unit-sachet"),
                odoo.calls);
    }

    @Test
    void processReversesWhenTheRowIsGone() {
        processor.process(exchange("d", List.of()));

        assertEquals(List.of("reverse " + DISPENSE_UUID), odoo.calls);
        assertTrue(partnersEnsured.isEmpty());
    }

    @Test
    void processLeavesStockAloneForAPendingRow() {
        processor.process(exchange("c", List.of(row("PENDING"))));

        assertTrue(odoo.calls.isEmpty());
    }

    @Test
    void processFailsWhenOdooFails() {
        odoo.failWith = new IllegalStateException("No product found for external ID");
        assertThrows(
                CamelExecutionException.class, () -> processor.process(exchange("u", List.of(row("COMPLETED")))));
    }

    private Exchange exchange(String operation, Object body) {
        Exchange exchange = new DefaultExchange(context);
        exchange.getMessage().setHeader(CommodityDispenseProcessor.HEADER_DISPENSE_UUID, DISPENSE_UUID);
        exchange.getMessage().setHeader(CommodityDispenseProcessor.HEADER_OPERATION, operation);
        exchange.getMessage().setBody(body);
        return exchange;
    }

    /** A row as the route's SQL returns it; MySQL gives the quantity as a double or decimal. */
    private static Map<String, Object> row(String status) {
        Map<String, Object> row = new HashMap<>();
        row.put("status", status);
        row.put("voided", 0);
        row.put("quantity", new BigDecimal("4"));
        row.put("batch_number", "LOT-A");
        row.put("quantity_units_uuid", "unit-sachet");
        row.put("concept_uuid", "concept-rutf");
        row.put("patient_uuid", "patient-1");
        row.put("location_uuid", "location-1");
        return row;
    }

    /** Records calls instead of calling Odoo. */
    private static class FakeInventoryClient extends OdooInventoryClient {

        final List<String> calls = new ArrayList<>();

        RuntimeException failWith;

        @Override
        public JsonNode dispense(
                String openmrsDrugUuid,
                double quantity,
                String companyExternalId,
                String openmrsOrderId,
                String patientExternalId,
                String lotName,
                String quantityUnitUuid) {
            if (failWith != null) {
                throw failWith;
            }
            calls.add(String.join(
                    " ",
                    "dispense",
                    openmrsDrugUuid,
                    String.valueOf(quantity),
                    companyExternalId,
                    openmrsOrderId,
                    patientExternalId,
                    lotName,
                    quantityUnitUuid));
            return null;
        }

        @Override
        public JsonNode reverse(String openmrsOrderId) {
            calls.add("reverse " + openmrsOrderId);
            return null;
        }
    }
}
