# Domínio acadêmico

Vocabulário da fundação de dados acadêmicos para alunos e professores.

## Language

**School (unidade)**:
Unidade educacional que delimita a organização dos dados acadêmicos e seu isolamento em relação às demais unidades.
_Avoid_: usar instituição ou rede como sinônimo de unidade.

**Enrollment (matrícula em oferta)**:
Vínculo de um aluno com uma oferta acadêmica, com vigência que preserva quando ele esteve matriculado.
_Avoid_: confundir esse vínculo com o número de matrícula do aluno (registration).

**TeacherAssignment (vínculo docente)**:
Vínculo de responsabilidade de um professor com uma oferta acadêmica, com vigência que preserva quando ele esteve associado à oferta.

**AcademicTerm (ano letivo)**:
Período anual que organiza as ofertas acadêmicas. Bimestres, trimestres e semestres são subdivisões desse período.
_Avoid_: usar bimestre, trimestre ou semestre como sinônimo de ano letivo.

**ClassSection (oferta acadêmica)**:
Oferta de uma disciplina para um grupo identificado de alunos em um ano letivo, como Matemática — 2ºA — 2026. Ofertas de disciplinas diferentes são distintas, mesmo quando compartilham a identificação 2ºA.
_Avoid_: usar turma-base como sinônimo de oferta acadêmica.

**Subdivisão letiva**:
Intervalo com início e fim dentro de um ano letivo, configurado por unidade, como bimestre, trimestre ou semestre. Cada avaliação pertence a uma subdivisão.

**Assessment (avaliação)**:
Avaliação de uma oferta acadêmica, com pontuação máxima positiva e peso positivo editável. Uma recuperação é outra avaliação, ligada à original, que preserva os resultados de ambas.

**AssessmentResult (resultado de avaliação)**:
Resultado de uma avaliação associado à matrícula do aluno na oferta em que ocorreu. Seu estado é avaliado, ausente, dispensado ou pendente; apenas avaliado possui pontuação, entre zero e o máximo da avaliação.

**Teacher (professor da unidade)**:
Registro de um professor em uma unidade educacional, identificado nessa unidade por sua matrícula funcional. A mesma pessoa pode possuir registros docentes distintos em unidades diferentes.

**Subject (disciplina)**:
Disciplina do catálogo de uma unidade educacional, identificada por um código único nessa unidade. Suas ofertas representam ocorrências concretas em um ano letivo.

**Vigência de vínculo**:
Intervalo de participação de um aluno ou responsabilidade de um professor em uma oferta, incluindo a data inicial e excluindo a data final. Sem encerramento antecipado, o vínculo permanece limitado ao ano letivo da oferta.
