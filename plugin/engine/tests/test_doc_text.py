from doc_text import digitize, paragraph

NAMES = {'K two point five': 'K2.5', 'H one hundred': 'H100', 'GPT three': 'GPT-3'}


def test_year():
    assert digitize('It began in two thousand and twenty-five.', {}) == 'It began in 2025.'


def test_thousands_separator():
    assert digitize('about eight thousand GPUs', {}) == 'about 8,000 GPUs'


def test_percent():
    assert digitize('cut by ninety-three point three percent', {}) == 'cut by 93.3%'


def test_dollars():
    assert digitize('It cost two hundred ninety-four thousand dollars.', {}) == 'It cost $294,000.'


def test_trillion_stays_a_word():
    assert digitize('one point two trillion pages', {}) == '1.2 trillion pages'


def test_days():
    assert digitize('fifty-four days', {}) == '54 days'


def test_no_numbers_unchanged():
    assert digitize('Nothing to change here.', {}) == 'Nothing to change here.'
    assert digitize('One trick saves memory.', {}) == 'One trick saves memory.'


def test_names_longest_first():
    assert digitize('One H one hundred and K two point five and GPT three.', NAMES) == 'One H100 and K2.5 and GPT-3.'


def test_hundred_and():
    assert digitize('one hundred and ninety billion', {}) == '190 billion'


def test_compound():
    assert digitize('the seventy-billion-parameter version', {}) == 'the 70-billion-parameter version'


def test_takeaway_line():
    sc = {'lines': [{'say': 'Eight thousand chips.'}, {'say': 'The takeaway: memory is two trillion bytes.'}]}
    assert paragraph(sc, {}) == '8,000 chips.\n\n**Takeaway card:** Memory is 2 trillion bytes.'


def test_not_a_year_before_a_noun():
    assert digitize('two thousand and forty-eight tokens', {}) == '2,048 tokens'


def test_year_after_in():
    assert digitize('In two thousand and twenty, GPT three', {'GPT three': 'GPT-3'}) == 'In 2020, GPT-3'


def test_year_mid_sentence_end():
    assert digitize('since mid two thousand and twenty-four.', {}) == 'since mid 2024.'


def test_name_needs_word_boundary():
    assert digitize('oh three and ohm three', {'oh three': 'o3'}) == 'o3 and ohm 3'
