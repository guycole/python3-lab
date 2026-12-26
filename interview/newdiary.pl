#!/usr/bin/perl -w
#
# Title:newdiary.pl
#
# Description:
#   Write the standard template for a diary file.
#
# Development Environment:
#   SunOS 5.6 (sun4m)
#   PERL 5.005
#
# Legalise:  
#   Copyright (C) 1998 Digital Burro, INC.
#
# Author:
#   G.S. Cole (gsc@acm.org)
#
# Maintenance History:
#   $Id: newdiary.pl,v 1.2 1999/11/07 20:16:00 gsc Exp $
#
#   $Log: newdiary.pl,v $
#   Revision 1.2  1999/11/07 20:16:00  gsc
#   Add meta keys, 4 digit year
#
#   Revision 1.1  1999/11/07 19:34:44  gsc
#   Initial Check In
#
#

chop($datestring = `date '+%D'`);
my($month, $day, $year) = split(/\//, $datestring);

if ($year < 30) {
  $year += 2000;
} else {
  $year += 1900;
}

$filedate = sprintf("%4.4d%2.2d%2.2d", $year, $month, $day);
$filename = sprintf("%s.html", $filedate);

die("file exists") if (-f $filename);

open(OUTFILE, "> $filename") || die("unable to open outfile");

print(OUTFILE "<!--\n");
$buffer = sprintf("Title:%s\n\n", $filename);
print(OUTFILE $buffer);
print(OUTFILE "Maintenance History:\n  \$Id\$\n\n  \$Log\$\n");
print(OUTFILE "-->\n\n");

print(OUTFILE "<HTML>\n<HEAD>\n");
$buffer = sprintf("<TITLE>%s</TITLE>\n", $filedate);
print(OUTFILE $buffer);

print(OUTFILE "<META NAME=\"DESCRIPTION\" CONTENT=\"diary\">\n");
$buffer = sprintf("<META NAME=\"KEYWORDS\" CONTENT=\"%s\">\n", $filedate);
print(OUTFILE $buffer);

print(OUTFILE "</HEAD>\n<BODY>\n\n");

print(OUTFILE "<HR>\n<A HREF=\"./index.html\">Diary Index</A>\n");
print(OUTFILE "<PRE>\$Id\$</PRE>\n");
print(OUTFILE "</BODY>\n</HTML>\n\n");

print(OUTFILE "<!--\n");
print(OUTFILE "#;;; Local Variables: ***\n");
print(OUTFILE "#;;; mode:html ***\n");
print(OUTFILE "#;;; End: ***\n");
print(OUTFILE "-->\n");

close(OUTFILE);
