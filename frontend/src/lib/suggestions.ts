// Starter questions shown on the empty chat page. Each names one company in
// the corpus (AAPL, MSFT, NVDA, AMZN, GOOGL; 10-Ks for fiscal 2021-2025) so
// retrieval can filter by ticker.
export const QUESTION_GROUPS = [
  {
    label: 'Revenue',
    questions: [
      'How does Apple describe iPhone and Services revenue in its latest 10-K?',
      'For Microsoft, what drove Azure and cloud revenue growth?',
      'What does Alphabet say about Google advertising revenue?',
      'How much did NVIDIA Data Center revenue grow in fiscal 2025, and why?',
    ],
  },
  {
    label: 'Risks',
    questions: [
      'What does NVIDIA say about data center demand and customer concentration?',
      'What supply chain risks does Apple describe?',
      'How does Alphabet describe antitrust and regulatory risks?',
      'What cybersecurity risks does Microsoft highlight?',
    ],
  },
  {
    label: 'Capital returns',
    questions: [
      'How much did Apple spend on share repurchases in fiscal 2024?',
      'What does Microsoft say about dividends and stock buybacks?',
      'How does Amazon describe its capital expenditures on infrastructure?',
      'What share repurchase program did Alphabet announce?',
    ],
  },
  {
    label: 'AI & strategy',
    questions: [
      'How does Microsoft describe its investments in artificial intelligence?',
      'How does Amazon describe AWS operating income and margins?',
      'What does NVIDIA say about export controls affecting its products?',
      'How does Alphabet describe Google Cloud growth and its AI offerings?',
    ],
  },
] as const
