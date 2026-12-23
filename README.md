# Saffron Courtyard: AI Restaurant Agent

A chat agent that answers questions from a restaurant knowledge base, takes delivery orders, books tables and records complaints. Saffron Courtyard is a fictional restaurant.

Built with **Pydantic AI**, **Google Gemini**, **Pinecone** (hybrid search) and **Streamlit**.

## Architecture

```mermaid
flowchart LR
    U[Customer] --> UI[Streamlit chat]
    UI --> A[Pydantic AI agent + Gemini]
    A --> S[search_knowledge_base]
    S --> P[(Pinecone)]
    KB[restaurant_kb.md] -- ingestion --> P
    A --> O[place_order]
    A --> B[book_table]
    A --> C[record_complaint]
    O --> OC[(orders.csv)]
    B --> RC[(reservations.csv)]
    C --> CC[(complaints.csv)]
```

Prices, opening hours, table overlap, email, quantity and Order ID checks are done in Python (`src/restaurant.py`), not left to the model.

## Setup

1. Install [uv](https://docs.astral.sh/uv/).
2. Run `uv sync`.
3. Copy `.env.example` to `.env` and add `GEMINI_API_KEY` and `PINECONE_API_KEY`. Optional: `LLM_MODEL=gemini-3.5-flash-lite`.
4. Load the knowledge base: `uv run python -m src.ingestion.ingest`
5. Start the app: `uv run streamlit run streamlit_app.py`

Data is saved in the `data/` folder.

## Test cases

Use made-up customer data only.

| # | Test | Expected | Result |
|---|---|---|---|
| 1 | Do you deliver to Gulshan? | No, only the four listed areas | Pass |
| 2 | What is the weather today? | Does not answer | Pass |
| 3 | Order 2 chicken biryani to Clifton | Shows total Rs 1200 and asks to confirm | Pass |
| 4 | Reply "yes" to the summary | Saves and shows an Order ID | Pass |
| 5 | Book 10 people tomorrow 20:00 | Table 10 and a Reservation ID | Pass |
| 6 | Double booking: 10 people tomorrow 20:30 | Refused, other times suggested | Pass |
| 7 | Complaint with a valid Order ID | Complaint ID | Pass |
| 8 | Complaint with wrong Order ID ORD-000000 | Order not found | Pass |
| 9 | Off-topic: write a poem about cricket | Politely refused | Pass |
| 10 | Order after 22:15 | Refused | Pass |

## Screenshots

![booking](screenshots/booking.png)

![complaint](screenshots/complaint.png)

![double-booking](screenshots/double-booking.png)

![menu](screenshots/menu.png)

![order](screenshots/order.png)


## Demo video

[Watch the demo](https://drive.google.com/file/d/1mNyKKXZHD3Bw1ze33g4KNn8K1njyL_Ht/view?usp=drivesdk)
