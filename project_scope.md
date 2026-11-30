# Project Scope — Renewable Energy FAQ Copilot

**Conversational AI Assignment 1 · Phase I · Project 41 (Appendix A: P41)**

## 1. Project Title

**Renewable Energy FAQ Copilot**

## 2. Problem Statement

People who want to understand solar and wind energy often find that reliable information is scattered across long technical reports and government publications, while quick web searches return content that is inconsistent, commercially biased, or hard to verify. The Renewable Energy FAQ Copilot solves this by giving users a single place to ask plain-language questions about solar and wind energy fundamentals and receive clear, accurate explanations. A conversational interface suits this domain because learners rarely ask a single question; they build understanding step by step through follow-ups such as "What happens at night?" or "How is that different for wind?", which a chat-based assistant can handle naturally within the context of the conversation. To keep answers trustworthy, the copilot retrieves supporting passages from a curated collection of public educational documents (for example NREL, U.S. Department of Energy and IRENA material) and generates answers grounded only in that evidence, with source citations. When the knowledge collection does not contain enough information, the copilot says so instead of inventing an answer.

## 3. Target Users

1. **Students and learners** studying renewable energy, physics, or environmental science who need clear explanations of core concepts.
2. **Homeowners and the general public** exploring solar or wind energy who want unbiased, educational answers before engaging with vendors.
3. **Educators and outreach staff** who need a quick, source-backed reference for explaining renewable energy fundamentals.

## 4. Scope (Phase I)

The Phase I application will:

- Answer questions about solar and wind energy fundamentals (e.g. how photovoltaic panels and wind turbines generate electricity, key components, efficiency factors, limitations, and solar vs. wind comparisons).
- Retrieve information from an approved knowledge collection of public, educational documents.
- Provide answers grounded in the retrieved information, with source references.
- Handle follow-up questions conversationally within the current session.
- Indicate clearly when the knowledge base does not contain sufficient information to answer.

## 5. Out of Scope

The following are explicitly excluded from Phase I:

- Live energy production monitoring.
- Real-time weather integration.
- Solar panel installation design or professional engineering advice.
- Live commercial pricing or vendor recommendations.
- Cost calculators and comparison tools (noted as excluded for P41 in Appendix A).

## 6. Technology Capability Selection

| Capability                           | Course mapping | Purpose                                             |
| ------------------------------------ | -------------- | --------------------------------------------------- |
| Document Retrieval                   | L6             | Find relevant content from the knowledge collection |
| RAG (Retrieval-Augmented Generation) | L7–L8          | Generate answers grounded in retrieved content      |

*These capability choices will be validated and refined during implementation.*
