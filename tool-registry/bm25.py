import re
import math
from collections import Counter

pattern = r"[a-z0-9]+"


# Lowercase the text and keep only runs of letters/digits, so underscores,
# colons and spaces all act as separators.
# tokenize("GITHUB_STAR_REPO: star the github repo")
#   -> ["github", "star", "repo", "star", "the", "github", "repo"]
def tokenize(text: str) -> list[str]:
    return re.findall(pattern, text.lower())


# Worked example used in all the comments below (the same toy corpus as in __main__):
#   doc 0: ["star", "github", "repo"]              (3 words)
#   doc 1: ["create", "github", "issue"]           (3 words)
#   doc 2: ["create", "jira", "issue", "create"]   (4 words)
class BM25:
    # Each doc must already be a list of tokens, e.g. ["github", "star", "repo"]
    def __init__(self, docs: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.k1 = k1  # how quickly repeating a word stops helping (saturation)
        self.b = b  # how much long documents are penalized (0 = not at all, 1 = fully)
        self.docs = docs

        # Words per document.  Example: [3, 3, 4]
        self.doc_lens = [len(doc) for doc in docs]

        # Average words per document.  Example: (3 + 3 + 4) / 3 = 3.333
        self.avg_doc_len = sum(self.doc_lens) / len(self.doc_lens)

        # ONE Counter per document: word -> how many times it appears IN THAT DOC.
        # Example: term_freqs[2] = {"create": 2, "jira": 1, "issue": 1}
        # every term_freq is actually a dictionary representation of the word counts in that document.
        self.term_freqs = [Counter(doc) for doc in docs]

        # ONE Counter for the whole corpus: word -> how many DOCUMENTS contain it.
        # set(doc) removes duplicates, so "create" counts once for doc 2 even though it appears twice.
        # Example: {"create": 2, "github": 2, "issue": 2, "star": 1, "repo": 1, "jira": 1}
        self.doc_freq = Counter()
        for doc in docs:
            for word in set(doc):
                self.doc_freq[word] += 1

    # Inverse document frequency: rare words matter more than common ones.
    #   idf = ln( (N - df + 0.5) / (df + 0.5) + 1 )
    # Example (N = 3):
    #   idf("star")   = ln( (3 - 1 + 0.5) / (1 + 0.5) + 1 ) = ln(2.667) = 0.9808   <- in 1 doc, rare
    #   idf("github") = ln( (3 - 2 + 0.5) / (2 + 0.5) + 1 ) = ln(1.600) = 0.4700   <- in 2 docs, common
    # The "+ 1" inside the log keeps idf positive even for a word that is in every doc.
    def idf(self, word: str) -> float:
        n_docs = len(self.docs)
        df = self.doc_freq.get(word, 0)
        return math.log((n_docs - df + 0.5) / (df + 0.5) + 1)

    # Score of ONE document (index i) for the query.
    #   for each query word:  idf * f * (k1 + 1) / ( f + k1 * (1 - b + b * doc_len / avg_doc_len) )
    # Example: query ["star", "github"] against doc 0 (3 words, avg 3.333):
    #   length part = 1 - 0.75 + 0.75 * 3 / 3.333 = 0.925
    #   "star":   f = 1 -> 0.9808 * 1 * 2.5 / (1 + 1.5 * 0.925) = 0.9808 * 1.0471 = 1.0270
    #   "github": f = 1 -> 0.4700 * 1.0471                                       = 0.4922
    #   total = 1.5192
    def score(self, query_tokens: list[str], i: int) -> float:
        doc_len = self.doc_lens[i]
        total = 0.0
        for word in query_tokens:
            f = self.term_freqs[i][word]  # Counter returns 0 for a missing word
            if f == 0:
                continue  # word not in this doc: adds nothing
            length_part = 1 - self.b + self.b * doc_len / self.avg_doc_len
            total += self.idf(word) * f * (self.k1 + 1) / (f + self.k1 * length_part)
        return total

    # Score of EVERY document, in the same order as docs.
    # Example: scores(["create", "issue"]) -> [0, 0.9843, 1.0621]
    #   doc 2 beats doc 1 because "create" appears twice in it, but only by a little:
    #   the second "create" is worth less than the first (saturation), and doc 2 is longer (b penalty).
    def scores(self, query_tokens: list[str]) -> list[float]:
        return [self.score(query_tokens, i) for i in range(len(self.docs))]

    # Indexes of the k best documents, best first.
    # Example: top_k(["create", "issue"], 2) -> [2, 1]
    def top_k(self, query_tokens: list[str], k: int) -> list[int]:
        all_scores = self.scores(query_tokens)
        ranked = sorted(
            range(len(all_scores)), key=lambda i: all_scores[i], reverse=True
        )
        return ranked[:k]


if __name__ == "__main__":
    print(tokenize("GITHUB_STAR_REPO: star the github repo"))

    docs = [
        ["star", "github", "repo"],
        ["create", "github", "issue"],
        ["create", "jira", "issue", "create"],
    ]
    bm25 = BM25(docs)

    print(f"avg_doc_len: {bm25.avg_doc_len:.3f}")  # expected 3.333
    print(f"doc_freq:    {dict(bm25.doc_freq)}")
    print(f"idf star:    {bm25.idf('star'):.4f}")  # expected 0.9808
    print(f"idf github:  {bm25.idf('github'):.4f}")  # expected 0.4700

    for query in [["star", "github"], ["create", "issue"]]:
        rounded = [round(s, 4) for s in bm25.scores(query)]
        print(f"{query} -> scores {rounded}, top_k {bm25.top_k(query, 3)}")
    # expected: ['star', 'github']  -> [1.5192, 0.4922, 0]  top [0, 1, 2]
    #           ['create', 'issue'] -> [0, 0.9843, 1.0621]  top [2, 1, 0]

    # Compare with the library. Its IDF is ln((N - df + 0.5) / (df + 0.5)), with no "+ 1":
    #   idf("star")   = ln(2.5 / 1.5) =  0.5108
    #   idf("github") = ln(1.5 / 2.5) = -0.5108   <- NEGATIVE: the word is in more than half the docs
    # The library replaces negative values with epsilon * average_idf = 0.25 * 0.0 = 0,
    # so on this tiny corpus "github", "create" and "issue" count for NOTHING:
    #   ['star', 'github']  -> [0.5349, 0, 0]   (only "star" counts)
    #   ['create', 'issue'] -> [0, 0, 0]        (no document matches at all!)
    # On the real 245-tool catalog almost no word is in more than half the tools, so the two
    # versions mostly agree there. That's why our formula keeps the "+ 1".
    from rank_bm25 import BM25Okapi

    lib = BM25Okapi(docs)
    for query in [["star", "github"], ["create", "issue"]]:
        print(
            f"rank_bm25 {query} -> {[round(float(s), 4) for s in lib.get_scores(query)]}"
        )
