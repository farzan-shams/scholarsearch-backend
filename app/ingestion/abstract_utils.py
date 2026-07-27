def reconstruct_abstract(inverted_index: dict | None) ->  str | None:
    
    if not inverted_index:
        return None
    
    position_word_pairs = []
    for word, positions in inverted_index.items():
        for position in positions:
            position_word_pairs.append((position, word))

    position_word_pairs.sort(key=lambda pair: pair[0])

    words_in_order = [word for _position, word in position_word_pairs]
    return " ".join(words_in_order)