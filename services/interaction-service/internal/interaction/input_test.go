package interaction

import (
	"strings"
	"testing"
)

func stringPointer(value string) *string {
	return &value
}

func TestValidateAcceptsValidInput(t *testing.T) {
	tests := []struct {
		name  string
		input Input
	}{
		{
			name: "minimal interaction",
			input: Input{
				UserID:  "usr_0001",
				MovieID: "507f1f77bcf86cd799439011",
				Rating:  4,
			},
		},
		{
			name: "rating one",
			input: Input{
				UserID:  "usr_2000",
				MovieID: "507F1F77BCF86CD799439011",
				Rating:  1,
			},
		},
		{
			name: "rating five with comment",
			input: Input{
				UserID:  "usr_0100",
				MovieID: "507f1f77bcf86cd799439011",
				Rating:  5,
				Comment: stringPointer("  Muy buena  "),
			},
		},
	}

	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			if err := Validate(&test.input); err != nil {
				t.Fatalf("Validate() error = %v", err)
			}
		})
	}
}

func TestValidateNormalizesComment(t *testing.T) {
	input := Input{
		UserID:  "usr_0001",
		MovieID: "507f1f77bcf86cd799439011",
		Rating:  4,
		Comment: stringPointer("  Hola mundo  "),
	}

	if err := Validate(&input); err != nil {
		t.Fatalf("Validate() error = %v", err)
	}
	if input.Comment == nil || *input.Comment != "Hola mundo" {
		t.Fatalf("comment = %v, want trimmed value", input.Comment)
	}
}

func TestValidateEmptyCommentBecomesNil(t *testing.T) {
	input := Input{
		UserID:  "usr_0001",
		MovieID: "507f1f77bcf86cd799439011",
		Rating:  4,
		Comment: stringPointer("   "),
	}

	if err := Validate(&input); err != nil {
		t.Fatalf("Validate() error = %v", err)
	}
	if input.Comment != nil {
		t.Fatalf("comment = %v, want nil", *input.Comment)
	}
}

func TestValidateRejectsInvalidInput(t *testing.T) {
	longComment := strings.Repeat("é", MaxCommentLength+1)
	validComment := strings.Repeat("é", MaxCommentLength)

	tests := []struct {
		name     string
		input    Input
		wantCode string
	}{
		{
			name:     "missing user",
			input:    Input{MovieID: "507f1f77bcf86cd799439011", Rating: 4},
			wantCode: CodeInvalidUserID,
		},
		{
			name:     "short user",
			input:    Input{UserID: "usr_1", MovieID: "507f1f77bcf86cd799439011", Rating: 4},
			wantCode: CodeInvalidUserID,
		},
		{
			name:     "non numeric user",
			input:    Input{UserID: "usr_abcd", MovieID: "507f1f77bcf86cd799439011", Rating: 4},
			wantCode: CodeInvalidUserID,
		},
		{
			name:     "wrong user prefix",
			input:    Input{UserID: "user_0001", MovieID: "507f1f77bcf86cd799439011", Rating: 4},
			wantCode: CodeInvalidUserID,
		},
		{
			name:     "missing movie",
			input:    Input{UserID: "usr_0001", Rating: 4},
			wantCode: CodeInvalidMovieID,
		},
		{
			name:     "short movie",
			input:    Input{UserID: "usr_0001", MovieID: "507f1f77", Rating: 4},
			wantCode: CodeInvalidMovieID,
		},
		{
			name:     "non hex movie",
			input:    Input{UserID: "usr_0001", MovieID: "507f1f77bcf86cd79943901z", Rating: 4},
			wantCode: CodeInvalidMovieID,
		},
		{
			name:     "rating zero",
			input:    Input{UserID: "usr_0001", MovieID: "507f1f77bcf86cd799439011", Rating: 0},
			wantCode: CodeInvalidRating,
		},
		{
			name:     "rating six",
			input:    Input{UserID: "usr_0001", MovieID: "507f1f77bcf86cd799439011", Rating: 6},
			wantCode: CodeInvalidRating,
		},
		{
			name:     "rating negative",
			input:    Input{UserID: "usr_0001", MovieID: "507f1f77bcf86cd799439011", Rating: -1},
			wantCode: CodeInvalidRating,
		},
		{
			name:     "comment too long",
			input:    Input{UserID: "usr_0001", MovieID: "507f1f77bcf86cd799439011", Rating: 4, Comment: &longComment},
			wantCode: CodeInvalidComment,
		},
	}

	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			err := Validate(&test.input)
			if err == nil {
				t.Fatal("Validate() error = nil, want validation error")
			}
			if err.Code != test.wantCode {
				t.Errorf("Validate() code = %q, want %q", err.Code, test.wantCode)
			}
		})
	}

	input := Input{
		UserID:  "usr_0001",
		MovieID: "507f1f77bcf86cd799439011",
		Rating:  4,
		Comment: &validComment,
	}
	if err := Validate(&input); err != nil {
		t.Fatalf("Validate() rejected a %d-rune comment: %v", MaxCommentLength, err)
	}
}
